#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare protected-object snapshots taken before and after a repair."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def load(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"missing snapshot: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"empty snapshot: {path}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"snapshot must be a JSON object: {path}")
    return data


def flatten(value, prefix=""):
    out = {}
    if isinstance(value, dict):
        for key in sorted(value):
            out.update(flatten(value[key], f"{prefix}.{key}" if prefix else str(key)))
    elif isinstance(value, list):
        out[prefix or "value"] = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        out[prefix or "value"] = value
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare before/after snapshots of objects that must not change."
    )
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--output", type=Path, help="write JSON result here")
    args = parser.parse_args()

    before = flatten(load(args.before))
    after = flatten(load(args.after))
    if not before or not after:
        raise SystemExit("empty comparison: record actual protected-object fields")

    missing = sorted(set(before) - set(after))
    added = sorted(set(after) - set(before))
    changed = [
        {"field": key, "before": before[key], "after": after[key]}
        for key in sorted(set(before) & set(after))
        if before[key] != after[key]
    ]

    result = {
        "ok": not (missing or added or changed),
        "changed": changed,
        "missing_after": missing,
        "added_after": added,
        "fields_compared": len(set(before) & set(after)),
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
