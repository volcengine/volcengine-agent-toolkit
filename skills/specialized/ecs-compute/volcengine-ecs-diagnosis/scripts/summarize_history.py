#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Summarize submitted historical evidence without asserting file recovery or authorization."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_contract import parse_time, validate_request, validate_response


def read_receipt(path, action):
    data = json.loads(Path(path).read_text())
    if not isinstance(data, dict):
        raise ValueError("receipt must be an object")
    command = data.get("command")
    if not isinstance(command, list) or command[:3] != ["ve", *action]:
        raise ValueError("wrong receipt action")
    if data.get("status") != "ok" or type(data.get("exit_code")) is not int or data["exit_code"] != 0:
        return data, None
    response = json.loads(data["stdout"])
    if not isinstance(response, dict) or response.get("ResponseMetadata", {}).get("Error"):
        raise ValueError("invalid successful receipt")
    return data, response


def build(context_path, audit_path, snapshot_path=None, guest_path=None):
    context = json.loads(Path(context_path).read_text())
    if not isinstance(context, dict) or not isinstance(context.get("audit_window"), dict):
        raise ValueError("bound audit window required")
    resource = context["audit_window"].get("resource_id")
    if not isinstance(resource, str) or not re.fullmatch(r"vol-[A-Za-z0-9-]+", resource):
        raise ValueError("exact volume required")
    audit, response = read_receipt(audit_path, ("cloudtrail", "LookupEvents"))
    request = validate_request(audit["command"], context)
    complete = False
    actions = []
    failed_actions = []
    if response is not None:
        validate_response(response, request)
        complete = not bool(response["Result"].get("NextToken"))
        for event in response["Result"]["Trails"]:
            if event.get("ErrorCode"):
                name, code = event.get("EventName"), event["ErrorCode"]
                if isinstance(name, str) and isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", name) and re.fullmatch(r"[A-Za-z0-9_.-]+", code):
                    failed_actions.append(f"- {parse_time(event['EventTime']).isoformat()}：{name}，错误 {code}；不代表动作成功。")
            if event.get("EventName") != "RollbackVolume" or event.get("ErrorCode") != "":
                continue
            try:
                detail = event.get("EventDetail", {})
                detail = json.loads(detail) if isinstance(detail, str) else detail
                parameters = detail.get("RequestParameters")
                parameters = json.loads(parameters) if isinstance(parameters, str) else parameters
                snapshot = parameters.get("SnapshotId")
                if parameters.get("VolumeId") != resource or not isinstance(snapshot, str):
                    continue
                if not re.fullmatch(r"snap-[A-Za-z0-9-]+", snapshot):
                    continue
            except (ValueError, TypeError, AttributeError):
                continue
            actions.append({"time": parse_time(event["EventTime"]).isoformat(), "volume_id": resource, "snapshot_id": snapshot})
    actions.sort(key=lambda event: event["time"])
    metadata = []
    if snapshot_path:
        _, snapshots = read_receipt(snapshot_path, ("storageebs", "DescribeSnapshots"))
        if snapshots:
            entries = snapshots.get("Result", {}).get("Snapshots")
            if not isinstance(entries, list):
                raise ValueError("snapshot result missing")
            for entry in entries:
                if not isinstance(entry, dict) or entry.get("VolumeId") != resource:
                    continue
                if any(entry.get("SnapshotId") == action["snapshot_id"] for action in actions):
                    created = parse_time(entry["CreationTime"]).isoformat()
                    metadata.append({"snapshot_id": entry["SnapshotId"], "created": created})
    observation = "现场摘要未提供；当前空间未验证。"
    if guest_path:
        text = Path(guest_path).read_text()
        match = re.search(r"(?<![A-Za-z0-9_])used=(\d{1,3})%", text)
        if match and int(match[1]) <= 100:
            usage = int(match[1])
            observation = f"用户/宿主现场摘要：字节使用率 {usage}%。" + ("当前空间紧张。" if usage >= 90 else "仅覆盖该摘要采样。")
        if re.search(r"(?<![A-Za-z0-9_])deleted_handles=0\b", text):
            observation += " 当前摘要未见 deleted 句柄，不覆盖清理时刻。"
    verdict = "rollback_observed_contents_unverified" if actions else "history_unverified"
    conclusion = (
        "观察到目标卷执行回滚，能解释文件重现；实际恢复内容、清理效果及其他历史写入未核验。"
        if actions else "历史恢复动作未核实，根因未确认。"
    )
    rows = "\n".join(
        f"- {action['time']}：RollbackVolume，目标 `{resource}`，来源 `{action['snapshot_id']}`，审计 ErrorCode 为空。"
        for action in actions
    ) or "- 未取得可核对目标及来源快照的成功回滚事件。"
    meta_rows = "\n".join(f"- `{entry['snapshot_id']}`：元数据创建时间 {entry['created']}。" for entry in metadata)
    coverage = "所提交响应没有续页标记；不证明所有历史均已覆盖。" if complete else "查询失败或分页未完成，仅覆盖已取得的响应。"
    markdown = (
        "# 历史动作观察报告\n\n## 结论\n" + conclusion +
        "\n\n## 通俗解释\n" + conclusion +
        "\n\n## 当前观察\n" + observation +
        "\n\n## 历史动作\n" + rows +
        "\n\n## 失败审计动作\n" + ("\n".join(failed_actions) or "- 所提交响应未列出失败动作，不外推全历史。") +
        "\n\n## 快照元数据\n" + (meta_rows or "- 未取得对应快照元数据。") +
        "\n元数据不是审计动作，也不证明快照包含这些文件。\n\n## 范围\n" +
        f"- 目标：`{resource}`；窗口：{context['audit_window']['start']} 至 {context['audit_window']['end']}。\n" +
        "- " + coverage +
        "\n\n## 未验证\n- 清理实际效果、历史写入和实际恢复内容。\n- 回滚发起者、授权及目的。\n" +
        "- 各来源挂载时间与实际操作的因果关系；不猜测自动卸载或审计落库时间。\n" +
        "\n## 下一步\n核对实际回滚的发起者、授权与目的；不修改策略、不删除快照、不再次清理验证。\n" +
        "\n## 证据边界\n本报告仅整理提交的回执和现场摘要，不证明来源真实性、唯一根因或业务恢复。\n"
    )
    return {"verdict": verdict, "root_cause_verified": False, "coverage_complete": complete,
            "validation_scope": "submitted_history_receipts_only", "actions": actions,
            "audit_sha256": hashlib.sha256(Path(audit_path).read_bytes()).hexdigest(), "markdown": markdown}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, type=Path)
    parser.add_argument("--audit", required=True, type=Path)
    parser.add_argument("--snapshots", type=Path)
    parser.add_argument("--guest", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = build(args.context, args.audit, args.snapshots, args.guest)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result["markdown"])
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        parser.exit(2, "Invalid evidence or existing output; no conclusion emitted.\n")
    print(json.dumps({key: value for key, value in result.items() if key not in {"markdown", "actions"}}))


if __name__ == "__main__":
    main()
