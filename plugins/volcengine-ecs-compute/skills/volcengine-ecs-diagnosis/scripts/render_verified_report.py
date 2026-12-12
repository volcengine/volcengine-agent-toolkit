#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render a bounded HTTP observation report, not a root-cause diagnosis."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def build(receipt_path, project, instance):
    receipt_path = Path(receipt_path)
    data = json.loads(receipt_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("receipt must be an object")
    command = data.get("command")
    if not isinstance(command, list) or len(command) != 2 or command[0] != "curl":
        raise ValueError("expected bounded curl receipt")
    url = urlsplit(command[1])
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query:
        raise ValueError("invalid or sensitive URL")
    exit_code = data.get("exit_code")
    if type(exit_code) is not int:
        raise ValueError("missing command exit code")
    stdout = data.get("stdout")
    if not isinstance(stdout, str):
        raise ValueError("missing response")
    codes = re.findall(r"^HTTP_CODE=(\d{3})$", stdout, re.M)
    if len(codes) != 1 or (exit_code == 0 and codes[0] == "000"):
        raise ValueError("missing or inconsistent HTTP status")
    code = codes[0]
    if not re.fullmatch(r"i-[A-Za-z0-9-]+", instance):
        raise ValueError("invalid instance")
    if not project or re.match(r"^(i|sg|vol)-", project):
        raise ValueError("invalid project")
    observed = exit_code == 0 and code != "000"
    conclusion = (
        f"该次请求取得 HTTP {code} 响应，只确认该采样时点的响应，业务内容未独立核验。"
        if observed else
        f"该次请求失败（独立退出码 {exit_code}，HTTP {code}），根因未确认。"
    )
    markdown = (
        "# HTTP 观察报告\n\n"
        f"## 结论\n项目 `{project}`、用户指定实例 `{instance}`：{conclusion}\n\n"
        "## 通俗解释\n本次只检查指定入口的一次有界请求。"
        "请求结果不证明域名归属、实例健康或安全组为故障原因。\n\n"
        "## 必要证据\n"
        f"- 入口：`{command[1]}`\n"
        f"- 独立退出码：{exit_code}\n- HTTP 状态：{code}\n"
        f"- 来源回执：`{receipt_path.name}`\n\n"
        "## 未验证与限制\n"
        "- DNS 独立解析结果未核实，连接地址不是 DNS 查询证据。\n"
        "- 原入口与用户指定实例的绑定、实际来源路径未核实。\n"
        "- Guest、应用、有效安全策略和业务内容未核实。\n"
        "- 未执行资源变更；当前证据不能确认或排除任何具体根因。\n\n"
        "## 最小下一步\n核对原入口的实际绑定和请求来源，"
        "再选择能区分候选的一项授权只读证据；不按猜测添加规则或重启。\n"
    )
    return {
        "verdict": "http_response_observed" if observed else "request_failed_cause_unverified",
        "root_cause_verified": False,
        "validation_scope": "submitted_http_receipt_only",
        "receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        "markdown": markdown,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--project", required=True)
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = build(args.receipt, args.project, args.instance_id)
        temporary = args.output.with_suffix(args.output.suffix + ".partial")
        temporary.write_text(result["markdown"], encoding="utf-8")
        temporary.replace(args.output)
    except (ValueError, TypeError, OSError):
        parser.exit(2, "Invalid observation receipt or report path; no conclusion emitted.\n")
    print(json.dumps({key: value for key, value in result.items() if key != "markdown"}))


if __name__ == "__main__":
    main()
