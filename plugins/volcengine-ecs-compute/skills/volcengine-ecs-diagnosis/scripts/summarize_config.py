#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extract explicitly permitted non-secret configuration keys without evaluation."""

import argparse
import json
import re
from pathlib import Path


ALLOWED = {"DB_HOST", "DB_PORT", "DB_NAME", "DATABASE_HOST", "DATABASE_PORT", "DATABASE_NAME"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--keys", required=True, nargs="+")
    args = parser.parse_args()
    keys = set(args.keys)
    if not keys or not keys <= ALLOWED:
        parser.exit(2, "Requested keys are not in the non-secret allowlist.\n")
    fields = {}
    try:
        if args.input.stat().st_size > 1024 * 1024:
            raise ValueError()
        for line in args.input.read_text(encoding="utf-8").splitlines():
            match = re.fullmatch(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*", line)
            if not match or match[1] not in keys:
                continue
            key, value = match.groups()
            value = value.strip("\"'")
            if key in fields or not value or not re.fullmatch(r"[A-Za-z0-9_.:-]+", value):
                raise ValueError()
            if key.endswith("PORT") and (not value.isdigit() or not 1 <= int(value) <= 65535):
                raise ValueError()
            fields[key] = value
        if set(fields) != keys:
            raise ValueError()
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Configuration missing, ambiguous or outside permitted value syntax; no values emitted.\n")
    print(json.dumps({"fields": fields, "scope": "requested_non_secret_keys",
                      "note": "Source bytes parsed locally; other fields not emitted. Content classification is not guaranteed."}))


if __name__ == "__main__":
    main()
