#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build and validate the fixed seven-day ECS system-event window."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


WINDOW = timedelta(days=7)


def parse_rfc3339(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("event window end must include a timezone")
    return parsed.astimezone(timezone.utc)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", required=True, help="RFC3339 query end time")
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    end = parse_rfc3339(args.end)
    start = end - WINDOW
    seconds = int((end - start).total_seconds())
    if seconds != 7 * 24 * 60 * 60:
        raise ValueError("event window must be exactly seven days")

    result = {
        "start_iso": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_iso": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        # Keep the short names for callers created before the explicit time contract.
        "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": seconds,
    }
    args.output.write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
