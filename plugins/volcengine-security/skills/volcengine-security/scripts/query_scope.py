"""Compute time windows and verify coverage of caller-supplied page summaries."""

import argparse
import json
import sys
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def timestamp(value, zone):
    instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if instant.utcoffset() is not None:
        return instant
    local = instant.replace(tzinfo=zone)
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise ValueError("this local time requires an explicit UTC offset")
    return local


def window(args):
    zone = ZoneInfo(args.zone) if args.zone else timezone(timedelta(hours=8))
    end = timestamp(args.as_of, zone) if args.as_of is not None else datetime.now(zone)
    if args.kind == "last-72-hours":
        start = end.astimezone(timezone.utc) - timedelta(hours=72)
    elif args.kind == "last-night":
        local = end.astimezone(zone)
        start = datetime.combine(local.date() - timedelta(days=1), time(18), zone)
        end = min(end, datetime.combine(local.date(), time(9), zone))
    else:
        start = timestamp(args.start, zone)
        end = min(end, timestamp(args.end, zone))
    if start >= end:
        raise ValueError("window start must precede the effective end")
    return {
        "start": start.astimezone(zone).isoformat(),
        "end": end.astimezone(zone).isoformat(),
        "start_seconds": int(start.timestamp()),
        "end_seconds": int(end.timestamp()),
        "zone": args.zone or "UTC+08:00",
    }


def coverage(data):
    scope = data["scope"]
    pages = data["pages"]
    if not isinstance(scope, dict) or not scope or not isinstance(pages, list):
        raise ValueError("expected a nonempty scope and a page array")
    result = {"scope": scope, "complete": False, "pages_read": 0, "records": 0}
    expected = None
    visited = set()
    for page in pages:
        if not isinstance(page, dict) or page.get("scope") != scope:
            return dict(result, reason="scope_mismatch")
        if "cursor" not in page or page["cursor"] != expected:
            return dict(result, reason="unexpected_cursor")
        if page.get("error"):
            return dict(result, reason="page_failed", error=page["error"])
        count = page.get("count")
        if type(count) is not int or count < 0 or "next_cursor" not in page:
            return dict(result, reason="invalid_page")
        cursor = page["next_cursor"]
        if cursor is not None and (not isinstance(cursor, str) or not cursor):
            return dict(result, reason="invalid_cursor")
        result["pages_read"] += 1
        result["records"] += count
        if cursor is None:
            complete = result["pages_read"] == len(pages)
            return dict(result, complete=complete, reason=None if complete else "trailing_pages")
        if cursor in visited:
            return dict(result, reason="repeated_cursor")
        visited.add(cursor)
        expected = cursor
    return dict(result, reason="missing_page", expected_cursor=expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    times = modes.add_parser("window")
    times.add_argument(
        "--kind",
        choices=["last-night", "last-72-hours", "explicit", "custom"],
        default="explicit",
        help="window kind (default: explicit; custom is an alias for explicit)",
    )
    times.add_argument("--zone")
    times.add_argument("--as-of", help="reference time and upper bound (default: current time)")
    times.add_argument("--start")
    times.add_argument("--end")
    pages = modes.add_parser("pages")
    pages.add_argument("file", nargs="?", type=argparse.FileType("r"), default=sys.stdin)
    args = parser.parse_args()
    if args.mode == "window":
        if args.kind == "custom":
            args.kind = "explicit"
        if args.kind == "explicit" and not (args.start and args.end):
            parser.error("explicit windows require --start and --end")
    try:
        result = window(args) if args.mode == "window" else coverage(json.load(args.file))
    except (TypeError, ValueError, KeyError, ZoneInfoNotFoundError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
