#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare supplied security-group snapshots without performing any repair."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from restore_security_rule import configuration


def load(path, group):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("ResponseMetadata", {}).get("Error"):
        raise ValueError("invalid or failed response")
    result = data.get("Result")
    if not isinstance(result, dict) or result.get("SecurityGroupId") != group:
        raise ValueError("group mismatch")
    rules = configuration(result).get("Permissions")
    if not isinstance(rules, list) or not rules or not all(isinstance(rule, dict) for rule in rules):
        raise ValueError("missing rules")
    indexed = {}
    for rule in rules:
        identifier = rule.get("SecurityGroupRuleId")
        if not isinstance(identifier, str) or identifier in indexed:
            raise ValueError("missing or duplicate rule ID")
        indexed[identifier] = rule
    return indexed


def build(before_path, after_path, group, rule_id, old_cidr, new_cidr, probe_path=None):
    before = load(before_path, group)
    after = load(after_path, group)
    if set(before) != set(after) or rule_id not in before:
        raise ValueError("rule set mismatch")
    expected = {identifier: dict(rule) for identifier, rule in before.items()}
    if expected[rule_id].get("CidrIp") != old_cidr or old_cidr == new_cidr:
        raise ValueError("original value mismatch")
    expected[rule_id]["CidrIp"] = new_cidr
    if after != expected:
        raise ValueError("changes outside the supplied target")
    sample = "业务未验证。"
    if probe_path:
        probe = json.loads(Path(probe_path).read_text())
        if not isinstance(probe, dict):
            raise ValueError("probe receipt must be an object")
        command = probe.get("command")
        if not isinstance(command, list) or len(command) != 2 or command[0] != "curl":
            raise ValueError("bounded probe receipt required")
        url = urlsplit(command[1])
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("invalid probe URL")
        if type(probe.get("exit_code")) is not int or not isinstance(probe.get("stdout"), str):
            raise ValueError("probe status missing")
        codes = re.findall(r"^HTTP_CODE=(\d{3})$", probe["stdout"], re.M)
        if len(codes) != 1:
            raise ValueError("one HTTP status required")
        if probe["exit_code"] == 0 and probe.get("status") == "ok" and codes[0] != "000":
            sample = f"独立入口一次采样取得 HTTP {codes[0]} 响应；业务预期内容、其他路径和持续恢复未验证。"
        else:
            sample = f"独立入口采样失败或回执未成功（退出码 {probe['exit_code']}，HTTP {codes[0]}）；业务未验证。"
    markdown = (
        "# 安全组配置观察报告\n\n"
        "## 结论\n"
        f"给定前后响应中，安全组 `{group}` 的规则 `{rule_id}` "
        f"仅 CidrIp 从 `{old_cidr}` 变为 `{new_cidr}`。配置变化已观察；{sample}\n\n"
        "## 证据边界\n"
        "- 已比较给定响应中的规则 ID 集合和全部字段，仅目标字段有差异。\n"
        "- 本工具未执行修改，不证明授权真实、响应可信或完整分页。\n"
        "- 未取得原来源、原入口、业务内容和独立退出码的完整验收证据。\n"
        "- 不据配置回读宣布业务恢复，不建议在另一个账号重复修改。\n\n"
        "## 未验证\n"
        "- 授权真实性、响应来源与完整查询范围。\n"
        "- 原业务预期、其他路径、持续恢复及共享资源影响。\n\n"
        "## 最小下一步\n"
        "计划哈希和测试回执不得跨账号或环境复用；新环境须重新核实目标、基线、身份与授权并生成新计划。\n"
        "核对已有写回执及当前实际状态，按原授权验证业务；未获新授权不重做修改。\n"
        "出方向规则的目的 CIDR 应从原实例向允许和禁止的目的地址验证，"
        "不能把目的地址当作请求来源。实际探测须另行核对授权与副作用。\n"
    )
    return {
        "verdict": "authorized_configuration_observed",
        "business_verified": False,
        "validation_scope": "supplied_snapshot_diff_only",
        "before_sha256": hashlib.sha256(Path(before_path).read_bytes()).hexdigest(),
        "after_sha256": hashlib.sha256(Path(after_path).read_bytes()).hexdigest(),
        "markdown": markdown,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--group-id", required=True)
    parser.add_argument("--rule-id", required=True)
    parser.add_argument("--old-cidr", required=True)
    parser.add_argument("--new-cidr", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--probe", type=Path)
    args = parser.parse_args()
    try:
        result = build(args.before, args.after, args.group_id, args.rule_id, args.old_cidr, args.new_cidr, args.probe)
        temporary = args.output.with_suffix(args.output.suffix + ".partial")
        temporary.write_text(result["markdown"], encoding="utf-8")
        temporary.replace(args.output)
    except (ValueError, TypeError, AttributeError, OSError):
        parser.exit(2, "Invalid snapshots, scope or output; no verified conclusion emitted.\n")
    print(json.dumps({key: value for key, value in result.items() if key != "markdown"}))


if __name__ == "__main__":
    raise SystemExit(main())
