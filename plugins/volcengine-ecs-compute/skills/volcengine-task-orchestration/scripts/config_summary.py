#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Emit allowlisted nonsecret fields inside the trusted source environment."""

import argparse
import json
import re
from pathlib import Path


ALLOWED = {"DB_HOST", "DB_PORT", "DB_NAME", "DATABASE_HOST", "DATABASE_PORT", "DATABASE_NAME"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--keys", nargs="+", required=True)
    args = parser.parse_args()
    keys = set(args.keys)
    fields = {}
    try:
        if not keys <= ALLOWED or args.input.stat().st_size > 1024 * 1024:
            raise ValueError()
        for line in args.input.read_text().splitlines():
            match = re.fullmatch(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*", line)
            if not match or match[1] not in keys:
                continue
            key, value = match.groups()
            value = value.strip("\"'")
            if key in fields or not re.fullmatch(r"[A-Za-z0-9_.:-]+", value):
                raise ValueError()
            if key.endswith("PORT") and (not value.isdigit() or not 1 <= int(value) <= 65535):
                raise ValueError()
            fields[key] = value
        if set(fields) != keys:
            raise ValueError()
    except (OSError, ValueError, UnicodeError):
        parser.exit(2, "Requested fields missing, ambiguous or disallowed; no values emitted.\n")
    print(json.dumps({"fields": fields, "scope": "explicit_nonsecret_keys",
                      "note": "Run inside the trusted source environment; key allowlisting does not prove content is nonsecret."}))


if __name__ == "__main__":
    main()
