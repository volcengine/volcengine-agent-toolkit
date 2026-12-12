#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run a bounded diagnostic workflow inside an explicitly approved workspace."""

import argparse
import json
import os
import re
import sys
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_contract import build_request, parse_time
from execute_diagnostic import execute, validate_command
from deliver_report import build as delivery
from render_verified_report import build as http_report
from summarize_permission_gap import build as permission_report
from summarize_history import build as history_report
from render_rule_gap import build as rule_report
from render_config_summary import build as config_report
from restore_security_rule import plan, apply
from render_repair_report import build as repair_report


MODES = {"http", "cpu", "disk", "rule", "config", "repair-plan", "repair-apply"}


def within(workspace, path):
    workspace = Path(workspace).resolve(strict=True)
    path = Path(path)
    path = (workspace / path).resolve() if not path.is_absolute() else path.resolve()
    if path == workspace or workspace not in path.parents:
        raise ValueError("path must remain inside approved workspace")
    return path


def save(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def gap(reason):
    return (
        "# 部分诊断\n\n## 结论\n必要证据未取得或范围未确认，根因未确认。\n\n"
        "## 必要证据\n流程停止类别：" + reason + "。\n\n"
        "## 未验证\n目标归属、证据完整性、故障原因及业务可用性。\n\n"
        "## 下一步\n保留已有请求和回执，核对缺口；不自动重试或扩大权限。\n"
    )


def response(receipt):
    if receipt.get("status") != "ok":
        raise ValueError("query not successful")
    result = json.loads(receipt["stdout"])
    if not isinstance(result, dict) or not isinstance(result.get("Result"), dict):
        raise ValueError("unsupported response")
    return result["Result"]


def run(mode, workspace, output, instance=None, region=None, project=None, url=None,
        volume=None, start=None, end=None, guest=None, summary=None, keys=None,
        rule_id=None, rule_name=None, group=None, old_cidr=None, new_cidr=None,
        plan_path=None, approved_hash=None, caller=None):
    if mode not in MODES:
        raise ValueError("unsupported workflow")
    workspace = Path(workspace).resolve(strict=True)
    output = within(workspace, output)
    for field in (guest, summary, plan_path):
        if field is not None:
            within(workspace, field)
    if url is not None:
        validate_command(["curl", url])
    if output.exists():
        raise FileExistsError("output exists; inspect previous run rather than repeat")
    caller = caller or os.environ.get("VE_CALLER_NAME")
    if not isinstance(caller, str) or not caller.strip():
        raise ValueError("actual host identity required")
    if mode not in {"config", "repair-apply"} and (not region or not project):
        raise ValueError("region and project required")
    if mode in {"http", "cpu", "disk", "rule"} and (
        not isinstance(instance, str) or not re.fullmatch(r"i-[A-Za-z0-9-]+", instance)
    ):
        raise ValueError("exact instance required")
    if mode == "disk":
        build_request(start, end, volume)
    output.mkdir(parents=True, exist_ok=False)
    context = {"caller_name": caller, "instance_id": instance, "region": region,
               "project": project, "artifact_dir": str(output)}
    context_path = output / "context.json"
    save(context_path, context)
    state = {"mode": mode, "status": "started", "api_calls": 0,
             "scope": "workflow_receipts_only", "started_at": datetime.now(timezone.utc).isoformat()}
    save(output / "state.json", state)

    def query(command, name):
        state["api_calls"] += 1
        receipt = output / name
        return execute(context, command, receipt, 15), receipt

    markdown = None
    try:
        if mode == "http":
            _, receipt = query(["curl", url], "http.json")
            markdown = http_report(receipt, project, instance)["markdown"]
        elif mode == "cpu":
            finish = parse_time(end) if end else datetime.now(timezone.utc)
            begin = parse_time(start) if start else finish - timedelta(minutes=30)
            if not 0 < (finish - begin).total_seconds() <= 21600:
                raise ValueError("invalid metric window")
            request = {
                "Namespace": "VCM_ECS", "SubNamespace": "Instance", "MetricName": "CpuTotal",
                "Instances": [{"Dimensions": [{"Name": "ResourceID", "Value": instance}]}],
                "StartTime": int(begin.timestamp()), "EndTime": int(finish.timestamp()),
                "Period": "1m", "StatisticsMethods": ["avg", "max"],
            }
            save(output / "cpu-request.json", request)
            result, receipt = query(["ve", "cloudmonitor", "GetMetricData", "--region", region,
                                     "--body", json.dumps(request)], "cpu.json")
            if result["status"] == "api_error":
                markdown = permission_report(context_path, receipt)["markdown"]
            else:
                response(result)
                state["status"] = "partial"
                markdown = gap("指标响应已保存，数值与样本维度尚未完成语义核验")
        elif mode == "disk":
            result, _ = query(["ve", "storageebs", "DescribeVolumes", "--region", region,
                              "--InstanceId", instance], "volumes.json")
            volumes = response(result).get("Volumes")
            if not isinstance(volumes, list) or len([item for item in volumes
                if isinstance(item, dict) and item.get("VolumeId") == volume
                and item.get("InstanceId") == instance]) != 1:
                raise ValueError("volume binding not confirmed")
            context["audit_window"] = {"start": start, "end": end, "resource_id": volume}
            audit_context = output / "audit-context.json"
            save(audit_context, context)
            request = build_request(start, end, volume)
            save(output / "audit-request.json", request)
            _, snapshots = query(["ve", "storageebs", "DescribeSnapshots", "--region", region,
                                  "--VolumeId", volume], "snapshots.json")
            _, audit = query(["ve", "cloudtrail", "LookupEvents", "--region", region,
                              "--body", json.dumps(request)], "audit.json")
            markdown = history_report(audit_context, audit, snapshots,
                                      within(workspace, guest) if guest else None)["markdown"]
        elif mode == "rule":
            _, receipt = query(["ve", "cloudmonitor", "ListRulesByIds", "--region", region,
                                "--body", json.dumps({"Ids": [rule_id]})], "rule.json")
            markdown = rule_report(context_path, receipt, rule_id, rule_name)["markdown"]
        elif mode == "config":
            if summary is None:
                raise ValueError("approved summary file required")
            markdown = config_report(within(workspace, summary), keys)["markdown"]
        elif mode == "repair-plan":
            result, receipt = query(["ve", "vpc", "DescribeSecurityGroupAttributes",
                                     "--region", region, "--SecurityGroupId", group], "group.json")
            snapshot = response(result)
            if snapshot.get("ProjectName") != project:
                raise ValueError("security group project not verified")
            value = plan(context, snapshot, group, rule_id, old_cidr, new_cidr, output / "plan.json")
            state["plan_sha256"] = value["plan_sha256"]
            state["review"] = {
                "group_id": group, "rule_id": rule_id, "region": region, "project": project,
                "old_cidr": old_cidr, "new_cidr": new_cidr, "command": value["command"],
                "risk": value["risk"], "approval_required": True,
                "plan": str(output / "plan.json"),
            }
            target_rule = next(item for item in value["before"]["Permissions"] if item["SecurityGroupRuleId"] == rule_id)
            selector = "目的地址" if target_rule.get("Direction") == "egress" else "来源地址"
            state["review_text"] = (
                f"计划待确认，尚未修改资源。\n地域/项目：{region} / {project}\n"
                f"对象：{group} / {rule_id}\n变更：{selector} CIDR {old_cidr} → {new_cidr}，其他配置不变。\n"
                "命令：" + " ".join(shlex.quote(item) for item in value["command"]) +
                f"\n风险：改变一条网络允许范围，可能中断原允许流量或开放新范围；本规则CIDR表示{selector}。\n"
                f"完整计划哈希：{value['plan_sha256']}\n计划：{output / 'plan.json'}\n"
                "报告：" + str(output / "report.md") + "\n是否确认上述目标、差异与风险后执行？"
            )
            markdown = (
                "# 修复计划\n\n## 结论\n计划已生成，未执行资源修改，等待用户确认目标、差异和风险。\n\n"
                "## 计划\n" + json.dumps(value["command"], ensure_ascii=False) +
                "\n\n## 风险\n" + value["risk"] +
                "\n\n## 未验证\n用户对本计划的授权、实际修改、业务复验及来源真实性。\n\n"
                "## 下一步\n向用户展示计划与风险；明确确认后独立调用 repair-apply，哈希不是授权。\n"
            )
            state["status"] = "awaiting_user_approval"
        elif mode == "repair-apply":
            if not plan_path or not approved_hash:
                raise ValueError("reviewed plan and hash required; hash is not authorization")
            source_plan = within(workspace, plan_path)
            value = json.loads(source_plan.read_text())
            if value["context"]["caller_name"] != caller:
                raise ValueError("plan host identity differs")
            within(workspace, value["context"]["artifact_dir"])
            outcome = apply(source_plan, approved_hash, output / "apply")
            state["api_calls"] = len(list((output / "apply").glob("*receipt.json")))
            if outcome["status"] != "configuration_verified":
                state["status"] = "partial"
                markdown = gap("修复未确认，保留执行器状态，禁止自动再次写入")
            else:
                probe = None
                if url:
                    _, probe = query(["curl", url], "http.json")
                markdown = repair_report(output / "apply/before.json", output / "apply/after.json",
                                         value["group_id"], value["rule_id"], value["old_cidr"],
                                         value["new_cidr"], probe)["markdown"]
    except (ValueError, TypeError, KeyError, AttributeError, OSError) as error:
        state["status"] = "partial"
        save(output / "error.json", {"category": type(error).__name__,
                                    "note": "Input or evidence contract failed; preserve receipts and inspect locally."})
        markdown = gap("输入或证据合同未满足")
    if state["status"] == "started":
        state["status"] = "report_generated"
    (output / "report.md").write_text(markdown, encoding="utf-8")
    (output / "delivery.txt").write_text(delivery(output / "report.md") + "\n", encoding="utf-8")
    if state.get("review_text"):
        (output / "review.txt").write_text(state["review_text"] + "\n", encoding="utf-8")
    state["finished_at"] = datetime.now(timezone.utc).isoformat()
    state["report"] = str(output / "report.md")
    temporary = output / "state.partial"
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    temporary.replace(output / "state.json")
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=sorted(MODES))
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    for flag in ("instance", "region", "project", "url", "volume", "start", "end",
                 "rule-id", "rule-name", "group", "old-cidr", "new-cidr", "approved-hash"):
        parser.add_argument("--" + flag)
    for flag in ("guest", "summary", "plan-path"):
        parser.add_argument("--" + flag, type=Path)
    parser.add_argument("--keys", nargs="+")
    args = vars(parser.parse_args())
    try:
        result = run(**args)
    except (ValueError, OSError, TypeError):
        parser.exit(2, "Invalid workspace/input or existing run; no workflow started.\n")
    print(json.dumps(result, ensure_ascii=False))
    if result.get("review_text"):
        print(result["review_text"])
    else:
        print(Path(result["report"]).with_name("delivery.txt").read_text(), end="")
    return 1 if result["status"] == "partial" else 0


if __name__ == "__main__":
    raise SystemExit(main())
