#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check a diagnosis artifact directory for evidence gaps before reporting."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


LAYERED_CASES = {
    "connectivity": [
        "instance.json",
        "cloud-assistant.json",
    ],
    "storage": [
        "instance.json",
        "volumes.json",
    ],
    "dns": [
        "instance.json",
        "private-zone.json",
        "records.json",
    ],
}


def check_file(path: Path) -> dict:
    if not path.is_file():
        return {"status": "missing", "detail": "file not found"}
    if path.stat().st_size == 0:
        return {"status": "empty", "detail": "zero bytes"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"status": "invalid", "detail": str(exc)}
    if not isinstance(data, dict):
        return {"status": "invalid_shape", "detail": "response must be an object"}
    metadata = data.get("ResponseMetadata", {})
    if not isinstance(metadata, dict):
        return {"status": "invalid_shape", "detail": "ResponseMetadata must be an object"}
    error = metadata.get("Error")
    if error:
        return {"status": "api_error", "detail": "API returned an error; inspect redacted source"}
    if "Result" not in data:
        return {"status": "no_result", "detail": "missing Result"}
    if not isinstance(data["Result"], (dict, list)):
        return {"status": "invalid_shape", "detail": "Result must be an object or array"}
    return {"status": "ok", "detail": ""}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Report missing or failed evidence files for a diagnosis."
    )
    parser.add_argument("--artifact-dir", required=True, type=Path)
    parser.add_argument(
        "--case",
        default="connectivity",
        choices=sorted(LAYERED_CASES),
        help="which layered scenario to check",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if not args.artifact_dir.is_dir():
        raise SystemExit(f"not a directory: {args.artifact_dir}")

    required = LAYERED_CASES[args.case]
    checks = {name: check_file(args.artifact_dir / name) for name in required}
    gaps = [name for name, item in checks.items() if item["status"] != "ok"]

    result = {
        "case": args.case,
        "artifact_dir": str(args.artifact_dir),
        "checks": checks,
        "gaps": gaps,
        "complete": not gaps,
        "validation_scope": "response_envelope_only",
        "semantic_verified": False,
        "note": "gaps must be reported as evidence gaps, never as healthy",
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
