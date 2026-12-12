#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render an unmatched rule observation without asserting resource absence."""

import argparse
import json
import re
from pathlib import Path


def build(context_path, receipt_path, rule_id, rule_name):
    context = json.loads(Path(context_path).read_text())
    receipt = json.loads(Path(receipt_path).read_text())
    if not isinstance(context, dict) or not isinstance(receipt, dict):
        raise ValueError("object inputs required")
    instance = context.get("instance_id")
    if not isinstance(instance, str) or not re.fullmatch(r"i-[A-Za-z0-9-]+", instance):
        raise ValueError("exact instance required")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", rule_id) or not re.fullmatch(r"[A-Za-z0-9_.-]+", rule_name):
        raise ValueError("bounded rule identity required")
    command = receipt.get("command")
    if not isinstance(command, list) or command[:3] != ["ve", "cloudmonitor", "ListRulesByIds"]:
        raise ValueError("exact rule query receipt required")
    if "--body" not in command:
        raise ValueError("explicit JSON Ids request required")
    request = json.loads(command[command.index("--body") + 1])
    if not isinstance(request, dict) or request.get("Ids") != [rule_id]:
        raise ValueError("request rule differs from target")
    if receipt.get("status") != "ok" or type(receipt.get("exit_code")) is not int or receipt["exit_code"] != 0:
        raise ValueError("successful rule query receipt required")
    response = json.loads(receipt["stdout"])
    if not isinstance(response, dict) or response.get("ResponseMetadata", {}).get("Error"):
        raise ValueError("failed response")
    result = response.get("Result")
    if not isinstance(result, dict) or not isinstance(result.get("Data"), list):
        raise ValueError("unsupported rule response shape")
    rows = result["Data"]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("invalid rule rows")
    if any(row.get("Id") == rule_id for row in rows):
        raise ValueError("target rule returned; inspect its actual binding rather than emit a missing-rule report")
    conclusion = f"该次规则查询未匹配 `{rule_id}` / `{rule_name}` 与实例 `{instance}`；目标告警状态未验证。"
    markdown = (
        "# 告警规则匹配缺口\n\n## 结论\n" + conclusion +
        "\n\n## 必要证据\n- 查询：cloudmonitor ListRulesByIds，Ids 为指定规则ID。\n"
        f"- 所提交响应包含 {len(rows)} 条记录，没有匹配指定规则ID；不引用其他对象的告警状态。\n"
        "\n## 未验证\n- 目标规则存在性、名称、地域/项目归属和实例绑定。\n"
        "- 目标告警状态、原观察窗口和完整查询覆盖。\n"
        "\n## 下一步\n核对目标规则的实际定义与可见性；有新证据后按原窗口和授权复验。"
        "不重复查询、不重跑压测、不延长窗口、不创建规则。\n"
        "\n## 边界\n仅整理提交响应，不能证明目标规则不存在或未注册，也不证明所有规则已查全。"
        "不以错对象、空结果或未知形状推断目标状态。\n"
    )
    return {"verdict": "target_rule_unverified", "validation_scope": "submitted_unmatched_rule_receipt_only",
            "markdown": markdown}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--rule-id", required=True)
    parser.add_argument("--rule-name", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = build(args.context, args.receipt, args.rule_id, args.rule_name)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result["markdown"])
    except (ValueError, TypeError, KeyError, AttributeError, OSError):
        parser.exit(2, "Unsupported or mismatched rule evidence; no absence conclusion emitted.\n")
    print(json.dumps({key: value for key, value in result.items() if key != "markdown"}))


if __name__ == "__main__":
    main()
