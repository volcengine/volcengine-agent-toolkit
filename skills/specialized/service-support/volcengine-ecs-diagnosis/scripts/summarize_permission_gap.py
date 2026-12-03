#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render a submitted metric denial without guessing policy or parameter correctness."""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path


def build(context_path, receipt_path):
    context = json.loads(Path(context_path).read_text())
    receipt = json.loads(Path(receipt_path).read_text())
    if not isinstance(context, dict) or not isinstance(receipt, dict):
        raise ValueError("object inputs required")
    if receipt.get("command", [])[:3] != ["ve", "cloudmonitor", "GetMetricData"]:
        raise ValueError("metric receipt required")
    response = json.loads(receipt["stdout"])
    error = response.get("ResponseMetadata", {}).get("Error", {})
    if receipt.get("status") != "api_error" or error.get("Code") != "AccessDenied":
        raise ValueError("AccessDenied receipt required")
    instance = context.get("instance_id")
    if not isinstance(instance, str) or not re.fullmatch(r"i-[A-Za-z0-9-]+", instance):
        raise ValueError("exact instance required")
    command = receipt["command"]
    metric = None
    window = "查询窗口未从请求核实。"
    if "--body" in command:
        request = json.loads(command[command.index("--body") + 1])
        metric = request.get("MetricName")
        if metric not in {"CpuTotal", "MemoryUsedUtilization"}:
            raise ValueError("unsupported metric")
        dimensions = [dimension for entry in request.get("Instances", []) for dimension in entry.get("Dimensions", [])]
        if not any(item.get("Name") == "ResourceID" and item.get("Value") == instance for item in dimensions):
            raise ValueError("metric instance mismatch")
        start, end = request.get("StartTime"), request.get("EndTime")
        if type(start) is not int or type(end) is not int or start >= end:
            raise ValueError("invalid metric window")
        window = f"请求窗口：{datetime.fromtimestamp(start, timezone.utc).isoformat()} 至 {datetime.fromtimestamp(end, timezone.utc).isoformat()}。"
    label = "CPU 水平" if metric == "CpuTotal" else "指标水平"
    conclusion = f"实例 `{instance}` 的该次指标查询返回 AccessDenied，数据未取得，无法判断{label}。"
    markdown = (
        "# 指标查询权限缺口\n\n## 结论\n" + conclusion +
        "\n\n## 通俗解释\n本次请求被拒，没有取得指标数值；错误码不证明参数正确，也不定位具体拒绝层。\n"
        "\n## 必要证据\n- 动作：cloudmonitor GetMetricData。\n- API 错误：AccessDenied。\n"
        + "- 指标：" + (metric or "请求指标未核实") + "。\n- " + window + "\n"
        "\n## 未验证\n- 实际云账号/角色、IAM 策略及拒绝原因。\n"
        "- 请求参数正确性、目标归属、指标数值与历史覆盖。\n"
        "- 当前 Guest 状态；当前采样不能替代原历史窗口。\n"
        "\n## 下一步\n停止该指标分支；让管理员核对实际认证身份、公开接口与授权合同。"
        "确认权限或目标确有变化后，再另获重查授权，不承诺重查必有数据。\n"
        "\n## 范围\n仅整理所提交的拒绝回执，不统计全部工具调用，不证明来源真实性或业务健康。\n"
    )
    return {"verdict": "metric_denied_data_unavailable", "validation_scope": "submitted_denial_receipt_only",
            "markdown": markdown}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = build(args.context, args.receipt)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result["markdown"])
    except (ValueError, TypeError, KeyError, AttributeError, OSError):
        parser.exit(2, "Invalid denial receipt or existing output; no conclusion emitted.\n")
    print(json.dumps({key: value for key, value in result.items() if key != "markdown"}))


if __name__ == "__main__":
    main()
