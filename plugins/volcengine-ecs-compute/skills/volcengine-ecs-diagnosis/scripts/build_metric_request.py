#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build one bounded ECS metric request."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


METRICS = {"CpuTotal", "MemoryUsedUtilization"}


def parse_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(
            "metric window times must be RFC3339/ISO 8601 strings with a timezone"
        ) from exc
    if parsed.tzinfo is None:
        raise ValueError(
            "metric window times must be RFC3339/ISO 8601 strings with a timezone"
        )
    return parsed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance-id", required=True)
    window = parser.add_mutually_exclusive_group()
    window.add_argument("--start")
    window.add_argument("--window", type=Path)
    parser.add_argument("--end")
    parser.add_argument("--metric", required=True, choices=sorted(METRICS))
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.instance_id.startswith("i-"):
        raise ValueError("expected an ECS instance ID")

    if args.window:
        data = json.loads(args.window.read_text(encoding="utf-8"))
        required = {"start_iso", "end_iso", "start_epoch", "end_epoch", "duration_seconds"}
        missing = required - data.keys()
        if missing:
            raise ValueError(f"metric window missing fields: {', '.join(sorted(missing))}")
        start = int(data["start_epoch"])
        end = int(data["end_epoch"])
        if int(parse_time(data["start_iso"]).timestamp()) != start:
            raise ValueError("metric window start ISO and epoch do not match")
        if int(parse_time(data["end_iso"]).timestamp()) != end:
            raise ValueError("metric window end ISO and epoch do not match")
        if int(data["duration_seconds"]) != end - start:
            raise ValueError("metric window duration does not match ISO and epoch")
    elif args.start and args.end:
        start = int(parse_time(args.start).timestamp())
        end = int(parse_time(args.end).timestamp())
    else:
        raise ValueError("provide --window or both --start and --end")
    if not 0 < end - start <= 21600:
        raise ValueError("metric window must be greater than 0 and at most 6 hours")

    request = {
        "Namespace": "VCM_ECS",
        "SubNamespace": "Instance",
        "MetricName": args.metric,
        "Instances": [
            {
                "Dimensions": [
                    {"Name": "ResourceID", "Value": args.instance_id},
                ]
            }
        ],
        "StartTime": start,
        "EndTime": end,
        "Period": "1m",
        "StatisticsMethods": ["avg", "max"],
    }
    args.output.write_text(json.dumps(request), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
