#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build a timezone-independent bounded metric window."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


DEFAULT_DURATION_SECONDS = 30 * 60
MAX_DURATION_SECONDS = 6 * 60 * 60


def parse_rfc3339(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("metric window end must be RFC3339/ISO 8601") from exc
    if parsed.tzinfo is None:
        raise ValueError("metric window end must include a timezone")
    return parsed.astimezone(timezone.utc)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    end = parser.add_mutually_exclusive_group()
    end.add_argument("--end", help="RFC3339 end time; defaults to current UTC time")
    end.add_argument(
        "--now",
        action="store_true",
        help="use current UTC time explicitly",
    )
    parser.add_argument(
        "--duration-seconds",
        type=int,
        default=DEFAULT_DURATION_SECONDS,
    )
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not 0 < args.duration_seconds <= MAX_DURATION_SECONDS:
        raise ValueError("metric window must be greater than 0 and at most 6 hours")

    end = parse_rfc3339(args.end) if args.end else datetime.now(timezone.utc)
    start = end - timedelta(seconds=args.duration_seconds)
    result = {
        "start_iso": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_iso": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "start_epoch": int(start.timestamp()),
        "end_epoch": int(end.timestamp()),
        "duration_seconds": args.duration_seconds,
        "timezone": "UTC",
    }
    args.output.write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
