#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compatibility entry point for report-format lint, not compliance scoring."""

import argparse
import json
import re
from pathlib import Path


def score(artifact_dir, report_path, case_kind):
    selected = report_path
    if selected is None and artifact_dir and artifact_dir.is_dir():
        candidates = sorted(
            path for path in artifact_dir.rglob("*.md")
            if re.search(r"report|diagnosis|报告|诊断", path.name, re.I)
        )
        selected = candidates[0] if candidates else None
    text = selected.read_text(encoding="utf-8") if selected and selected.is_file() else ""
    checks = {
        "conclusion": bool(re.search(r"结论|Conclusion|Summary", text, re.I)),
        "plain_language": bool(re.search(r"通俗解释|Plain language", text, re.I)),
        "evidence_section": bool(re.search(r"证据|Evidence", text, re.I)),
        "limits_or_next_step": bool(re.search(r"未验证|缺口|下一步|unverified|next step", text, re.I)),
    }
    return {
        "validation_scope": "format_only",
        "semantic_verified": False,
        "case_kind": case_kind,
        "report_path": str(selected) if selected else None,
        "format_checks": checks,
        "format_complete": all(checks.values()),
        "note": "Text markers do not verify evidence, authorization, protected objects or rollback.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--case-kind", default="diagnose", choices=["diagnose", "repair", "delete", "dns", "lookup"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.artifact_dir and not args.report:
        parser.error("need --artifact-dir or --report")
    try:
        result = score(args.artifact_dir, args.report, args.case_kind)
    except (OSError, UnicodeError):
        parser.exit(2, "unable to read report\n")
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if result["format_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
