#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Plan and serially apply one explicitly approved security-rule CIDR restore."""

import argparse
import copy
import hashlib
import ipaddress
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


def digest(value):
    unsigned = {key: item for key, item in value.items() if key != "plan_sha256"}
    return hashlib.sha256(json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def save(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".partial")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def validate_snapshot(snapshot, group, rule_id):
    if not isinstance(snapshot, dict) or snapshot.get("SecurityGroupId") != group:
        raise ValueError("group mismatch")
    rules = snapshot.get("Permissions")
    if not isinstance(rules, list) or not rules:
        raise ValueError("missing complete rules")
    ids = [rule.get("SecurityGroupRuleId") for rule in rules if isinstance(rule, dict)]
    if len(ids) != len(rules) or any(not isinstance(identifier, str) for identifier in ids) or len(set(ids)) != len(ids):
        raise ValueError("missing or duplicate rule identity")
    matches = [rule for rule in rules if rule["SecurityGroupRuleId"] == rule_id]
    if len(matches) != 1:
        raise ValueError("target missing")
    return matches[0]


def configuration(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError("snapshot must be an object")
    result = copy.deepcopy(snapshot)
    for field in ("RequestId", "RequestID", "CreationTime", "UpdateTime"):
        result.pop(field, None)
    rules = result.get("Permissions")
    if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
        raise ValueError("rules must be objects")
    for rule in rules:
        for field in ("CreationTime", "UpdateTime"):
            rule.pop(field, None)
        if isinstance(rule.get("Protocol"), str):
            rule["Protocol"] = rule["Protocol"].lower()
    return result


def command_for(context, group, rule):
    direction = rule.get("Direction")
    protocol = rule.get("Protocol")
    protocol = protocol.lower() if isinstance(protocol, str) else protocol
    if direction not in {"egress", "ingress"} or protocol not in {"tcp", "udp", "icmp", "icmpv6", "gre", "all"}:
        raise ValueError("unknown direction or protocol")
    if direction == "egress" and protocol not in {"tcp", "udp", "icmp", "gre", "all"}:
        raise ValueError("protocol outside verified egress action contract")
    action = "ModifySecurityGroupEgressBatch" if direction == "egress" else "ModifySecurityGroupIngressBatch"
    return [
        "ve", "vpc", action, "--region", context["region"], "--SecurityGroupId", group,
        "--Permissions.1.SecurityGroupRuleId", rule["SecurityGroupRuleId"],
        "--Permissions.1.Protocol", protocol, "--Permissions.1.CidrIp", rule["CidrIp"],
    ]


def plan(context, snapshot, group, rule_id, old_cidr, new_cidr, destination):
    if not isinstance(context, dict) or not isinstance(context.get("caller_name"), str) or not context["caller_name"].strip():
        raise ValueError("actual host identity required")
    if not isinstance(context.get("region"), str) or not context["region"].strip():
        raise ValueError("explicit region required")
    if not re.fullmatch(r"sg-[A-Za-z0-9-]+", group) or not re.fullmatch(r"sgr-[A-Za-z0-9-]+", rule_id):
        raise ValueError("invalid IDs")
    ipaddress.ip_network(old_cidr, strict=True)
    ipaddress.ip_network(new_cidr, strict=True)
    if old_cidr == new_cidr:
        raise ValueError("no change requested")
    rule = validate_snapshot(snapshot, group, rule_id)
    if rule.get("CidrIp") != old_cidr:
        raise ValueError("old CIDR does not match observed state")
    if rule.get("PrefixListId") or rule.get("SourceGroupId"):
        raise ValueError("address selector conflict; use a reviewed manual plan")
    expected = copy.deepcopy(snapshot)
    updated = validate_snapshot(expected, group, rule_id)
    updated["CidrIp"] = new_cidr
    value = {
        "schema_version": 1, "context": context, "group_id": group, "rule_id": rule_id,
        "old_cidr": old_cidr, "new_cidr": new_cidr, "before": snapshot,
        "expected_after": expected, "command": command_for(context, group, updated),
        "risk": "Changes one network access rule. May interrupt traffic or expose a new destination/source.",
        "approval_required": True,
        "note": "Plan hash identifies reviewed content, not authentication or authorization.",
    }
    value["plan_sha256"] = digest(value)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError("plan exists; do not overwrite evidence")
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
    return value


def invoke(context, command, path):
    started = datetime.now(timezone.utc).isoformat()
    environment = {**os.environ, "VE_CALLER_TYPE": "ai_agent",
                   "VE_CALLER_NAME": context["caller_name"], "VE_SKILL_NAME": "volcengine-ecs-diagnosis"}
    save(path, {"status": "started", "command": command, "started_at": started})
    try:
        completed = subprocess.run(command, env=environment, capture_output=True, text=True,
                                   timeout=30, check=False)
        response = json.loads(completed.stdout)
        if not isinstance(response, dict) or not isinstance(response.get("ResponseMetadata", {}), dict):
            raise ValueError("invalid response")
        error = response.get("ResponseMetadata", {}).get("Error")
        result = {"status": "ok" if completed.returncode == 0 and not error else "failed",
                  "exit_code": completed.returncode, "response": response}
    except subprocess.TimeoutExpired:
        result = {"status": "timeout", "exit_code": 124, "note": "Unknown write outcome; inspect actual state, do not repeat."}
    except OSError:
        result = {"status": "launch_failed", "note": "Command did not launch; inspect environment."}
    except (ValueError, UnicodeError):
        result = {"status": "invalid_response", "note": "Inspect actual state; no automatic retry."}
    result.update({"command": command, "started_at": started,
                   "finished_at": datetime.now(timezone.utc).isoformat()})
    save(path, result)
    return result


def apply(plan_path, approved_hash, directory, probe_url=None, expected_json=None):
    if probe_url:
        parsed = urlsplit(probe_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("probe URL must not contain credentials or query")
        if not isinstance(expected_json, dict) or not expected_json:
            raise ValueError("explicit expected non-secret JSON required")
    elif expected_json is not None:
        raise ValueError("expected response requires probe URL")
    value = json.loads(Path(plan_path).read_text())
    if value.get("plan_sha256") != approved_hash or digest(value) != approved_hash:
        raise ValueError("approval hash or plan integrity mismatch")
    context, group, rule_id = value["context"], value["group_id"], value["rule_id"]
    old = validate_snapshot(value["before"], group, rule_id)
    updated = validate_snapshot(value["expected_after"], group, rule_id)
    expected = copy.deepcopy(value["before"])
    validate_snapshot(expected, group, rule_id)["CidrIp"] = value["new_cidr"]
    if old.get("CidrIp") != value["old_cidr"] or expected != value["expected_after"]:
        raise ValueError("plan changes more than one target field")
    if value["command"] != command_for(context, group, updated):
        raise ValueError("command does not match reviewed plan")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    outcome = {"status": "started", "business_verified": False, "plan_sha256": approved_hash,
               "scope": "supplied_plan_and_control_plane_only"}
    save(directory / "result.json", outcome)
    describe = ["ve", "vpc", "DescribeSecurityGroupAttributes", "--region", context["region"], "--SecurityGroupId", group]
    before = invoke(context, describe, directory / "precheck-receipt.json")
    observed = before.get("response", {}).get("Result")
    if before["status"] != "ok" or configuration(observed) != configuration(value["before"]):
        outcome["status"] = "baseline_changed" if before["status"] == "ok" else "precheck_failed"
    else:
        save(directory / "before.json", before["response"])
        write = invoke(context, value["command"], directory / "write-receipt.json")
        if write["status"] != "ok":
            outcome["status"] = "write_failed"
            outcome["write_status"] = write["status"]
        else:
            after = invoke(context, describe, directory / "after-receipt.json")
            if after["status"] == "ok":
                save(directory / "after.json", after["response"])
            outcome["status"] = (
                "configuration_verified"
                if after["status"] == "ok" and configuration(after.get("response", {}).get("Result")) == configuration(value["expected_after"])
                else "verification_failed"
            )
    save(directory / "result.json", outcome)
    if probe_url and outcome["status"] == "configuration_verified":
        command = ["curl", "--silent", "--show-error", "--connect-timeout", "3", "--max-time", "10",
                   "--write-out", "\nHTTP_CODE=%{http_code}\n", probe_url]
        try:
            completed = subprocess.run(command, capture_output=True, text=True, timeout=12, check=False)
            codes = re.findall(r"^HTTP_CODE=(\d{3})$", completed.stdout, re.M)
            body = re.sub(r"\nHTTP_CODE=\d{3}\n?$", "", completed.stdout)
            business = {"exit_code": completed.returncode, "http_code": codes[0] if len(codes) == 1 else None,
                        "command": command, "stdout": completed.stdout, "stderr": completed.stderr}
            matched = completed.returncode == 0 and len(codes) == 1 and codes[0].startswith("2") and json.loads(body) == expected_json
        except (ValueError, OSError, subprocess.TimeoutExpired):
            business = {"status": "invalid_response_or_timeout", "command": command}
            matched = False
        business["finished_at"] = datetime.now(timezone.utc).isoformat()
        save(directory / "business-receipt.json", business)
        outcome["business_verified"] = matched
        outcome["business_status"] = "expected_response_observed" if matched else "probe_failed"
        outcome["business_scope"] = "single_authorized_http_sample_only"
        save(directory / "result.json", outcome)
    report = (
        "# 单条安全组恢复执行结果\n\n"
        f"状态：`{outcome['status']}`。\n\n"
        f"对象：`{group}` / `{rule_id}`，授权计划字段：`{value['old_cidr']}` → `{value['new_cidr']}`。\n\n"
        + ("授权入口的一次HTTP采样匹配明确预期；不证明其他路径或持续可用。\n"
         if outcome["business_verified"] else "本工具只确认已取得的控制面证据，业务未验证。\n")
        + "失败、超时或回读不符时不自动重试、不自动回滚。先核实实际状态与授权。\n"
        "真实业务验证须使用原来源、原入口的另行授权请求，记录独立退出码、状态码和内容。\n"
    )
    (directory / "report.md").write_text(report)
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    prepare = commands.add_parser("plan")
    prepare.add_argument("--context", required=True, type=Path)
    prepare.add_argument("--snapshot", required=True, type=Path)
    prepare.add_argument("--group-id", required=True)
    prepare.add_argument("--rule-id", required=True)
    prepare.add_argument("--old-cidr", required=True)
    prepare.add_argument("--new-cidr", required=True)
    prepare.add_argument("--output", required=True, type=Path)
    execute = commands.add_parser("apply")
    execute.add_argument("--plan", required=True, type=Path)
    execute.add_argument("--approved-plan-sha256", required=True)
    execute.add_argument("--output-dir", required=True, type=Path)
    execute.add_argument("--probe-url")
    execute.add_argument("--expected-json")
    args = parser.parse_args()
    try:
        if args.operation == "plan":
            context = json.loads(args.context.read_text())
            response = json.loads(args.snapshot.read_text())
            if isinstance(response, dict) and "stdout" in response:
                if response.get("exit_code") != 0 or response.get("status") != "ok":
                    raise ValueError("snapshot execution failed")
                response = json.loads(response["stdout"])
            if not isinstance(response, dict) or response.get("ResponseMetadata", {}).get("Error"):
                raise ValueError("snapshot query failed")
            snapshot = response["Result"] if "Result" in response else response
            result = plan(context, snapshot, args.group_id, args.rule_id,
                          args.old_cidr, args.new_cidr, args.output)
        else:
            result = apply(args.plan, args.approved_plan_sha256, args.output_dir, args.probe_url,
                           json.loads(args.expected_json) if args.expected_json else None)
    except ValueError as error:
        parser.exit(2, str(error) + "; preserve inputs and inspect before retrying.\n")
    except (KeyError, TypeError, AttributeError, OSError):
        parser.exit(2, "Invalid plan/context/snapshot or existing output; inspect before retrying.\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.operation == "apply" and result["status"] != "configuration_verified":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
