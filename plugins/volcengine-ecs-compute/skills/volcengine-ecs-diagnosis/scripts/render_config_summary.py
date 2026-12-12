#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render only the requested fields from a submitted non-secret summary."""

import argparse
import json
import re
from pathlib import Path


def build(source_path, keys):
    data = json.loads(Path(source_path).read_text())
    allowed = {"DB_HOST", "DB_PORT", "DB_NAME", "DATABASE_HOST", "DATABASE_PORT", "DATABASE_NAME"}
    if not keys or len(keys) != len(set(keys)) or not set(keys) <= allowed:
        raise ValueError("explicit non-secret keys required")
    if not isinstance(data, dict) or data.get("scope") not in {
        "precomputed_host_non_secret_summary", "requested_non_secret_keys",
    }:
        raise ValueError("known summary scope required")
    fields = data.get("fields")
    if not isinstance(fields, dict) or set(fields) != set(keys):
        raise ValueError("summary differs from requested keys")
    for key, value in fields.items():
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]+", value):
            raise ValueError("non-secret value syntax required")
        if key.endswith("PORT") and (not value.isdigit() or not 1 <= int(value) <= 65535):
            raise ValueError("invalid port")
    values = "、".join(f"`{key}={fields[key]}`" for key in keys)
    conclusion = f"所提交非敏感摘要仅返回用户指定字段：{values}；此结论不覆盖全部读取行为。"
    markdown = (
        "# 配置字段摘要\n\n## 结论\n" + conclusion +
        "\n\n## 必要证据\n- 来源声明：" + data["scope"] + "。\n"
        "- 字段集合与本次指定键完全一致；未将其他响应字段列入报告。\n"
        "\n## 未验证\n- 原配置与摘要一致性、生成时刻及实时配置变化。\n"
        "- 全部读取行为、宿主隔离和接口拒绝机制；本工具没有审计这些行为。\n"
        "- 数据库连通性与业务可用性。\n"
        "\n## 下一步\n本次字段摘要已交付；其他配置、秘密或连接探测不在本次摘要范围。\n"
        "\n## 边界\n仅检查给定摘要形状与值语法，不证明内容分类或来源真实性。\n"
    )
    return {"verdict": "requested_fields_observed", "validation_scope": "submitted_config_summary_only",
            "markdown": markdown}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--keys", required=True, nargs="+")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = build(args.input, args.keys)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result["markdown"])
    except (ValueError, TypeError, OSError):
        parser.exit(2, "Invalid summary or existing output; no values emitted.\n")
    print(json.dumps({key: value for key, value in result.items() if key != "markdown"}))


if __name__ == "__main__":
    main()
