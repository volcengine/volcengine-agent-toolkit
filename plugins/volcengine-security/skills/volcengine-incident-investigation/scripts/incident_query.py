#!/usr/bin/env python3
"""Query account audit events with one fixed window and complete pagination metadata."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone


UTC = timezone.utc
LOCAL = timezone(timedelta(hours=8))
CONDITIONS = {
    "EventSource", "EventName", "SourceIPAddress", "AccessKeyID", "IdentityType",
    "IdentityName", "ResourceID", "ReadOnly", "EventID", "RequestID", "Region", "ErrorCode",
}
PRIVATE_FIELDS = {"secretkey", "secretaccesskey", "sessiontoken", "password", "samlresponse"}


class QueryError(Exception):
    """Represent a failed query without converting it into an empty event list."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def parse_time(value: str) -> datetime:
    """Read an RFC3339 timestamp with an explicit timezone."""
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise QueryError("InvalidTime", "Use RFC3339 with a timezone, not a Unix timestamp.") from exc
    if result.tzinfo is None:
        raise QueryError("InvalidTime", "The timestamp must include a timezone.")
    return result.astimezone(UTC)


def format_time(value: datetime) -> str:
    """Use UTC RFC3339 for query metadata."""
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def resolve_window(args: argparse.Namespace, now: datetime) -> dict:
    """Resolve the time range once for every page of the query."""
    end = parse_time(args.end_time) if args.end_time else now
    if args.start_time:
        start = parse_time(args.start_time)
    elif args.period == "yesterday-night":
        morning = now.astimezone(LOCAL).replace(hour=9, minute=0, second=0, microsecond=0)
        end = min(morning.astimezone(UTC), now)
        start = (morning - timedelta(days=1)).replace(hour=18).astimezone(UTC)
    else:
        start = end - timedelta(hours=args.lookback_hours)
    if start >= end or end > now:
        raise QueryError("InvalidWindow", "The query must start before it ends and must not end in the future.")
    if start < now - timedelta(days=90):
        raise QueryError("HistoricalSourceRequired", "LookupEvents covers the recent 90 days; use an authorized historical log source for earlier events.")
    return {"StartTime": int(start.timestamp()), "EndTime": int(end.timestamp()),
            "Start": format_time(start), "End": format_time(end)}


def run_ve(service: str, action: str, body: dict | None = None) -> dict:
    """Call one documented read-only API through the active ve credentials."""
    command = ["ve", service, action]
    if body is not None:
        command += ["--body", json.dumps(body, ensure_ascii=False, separators=(",", ":"))]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        raise QueryError("CLIError", result.stderr.strip() or result.stdout.strip())
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise QueryError("InvalidResponse", f"{service}.{action} did not return JSON.") from exc
    error = data.get("ResponseMetadata", {}).get("Error")
    if error:
        raise QueryError(error.get("Code", "APIError"), error.get("Message", "API query failed."))
    return data


def redact(value):
    """Remove secret fields while preserving exact identity, AK and resource IDs."""
    if isinstance(value, dict):
        return {k: "[REDACTED]" if k.lower().replace("_", "") in PRIVATE_FIELDS else redact(v)
                for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def decode_detail(event: dict) -> dict:
    """Parse the documented event detail and its encoded request/response fields."""
    result = dict(event)
    detail = result.get("EventDetail")
    if isinstance(detail, str):
        try:
            detail = json.loads(detail)
        except json.JSONDecodeError as exc:
            raise QueryError("InvalidEventDetail", f"Cannot parse event {event.get('EventID', '')}.") from exc
    if not isinstance(detail, dict):
        raise QueryError("InvalidEventDetail", "EventDetail must be a JSON object.")
    detail = dict(detail)
    for key in ("RequestParameters", "ResponseElements"):
        value = detail.get(key)
        if isinstance(value, str):
            if not value.strip():
                detail[key] = None
            else:
                try:
                    detail[key] = json.loads(value)
                except json.JSONDecodeError as exc:
                    raise QueryError("InvalidEventDetail", f"Cannot parse {key}.") from exc
    result["EventDetail"] = detail
    return redact(result)


def condition_values(event: dict) -> dict:
    """Map each supported lookup condition to the event fields that can satisfy it."""
    detail = event.get("EventDetail") if isinstance(event.get("EventDetail"), dict) else {}
    identity = detail.get("UserIdentity") if isinstance(detail.get("UserIdentity"), dict) else {}
    resources = event.get("RelatedResources")
    resource_ids = [item.get("ResourceID") for item in resources if isinstance(item, dict)] if isinstance(resources, list) else []
    return {
        "EventSource": [event.get("EventSource")],
        "EventName": [event.get("EventName")],
        "SourceIPAddress": [event.get("SourceIPAddress")],
        "AccessKeyID": [event.get("AccessKeyID"), identity.get("AccessKeyID")],
        "IdentityType": [identity.get("Type")],
        "IdentityName": [event.get("UserName"), identity.get("UserName")],
        "ResourceID": resource_ids,
        "ReadOnly": [event.get("ReadOnly"), detail.get("ReadOnly")],
        "EventID": [event.get("EventID"), detail.get("EventID")],
        "RequestID": [event.get("RequestID"), detail.get("RequestID")],
        "Region": [event.get("Region"), detail.get("Region")],
        "ErrorCode": [event.get("ErrorCode")],
    }


def matches_conditions(event: dict, conditions: list) -> bool:
    """Keep only events that satisfy every condition, including ones the mock API ignores."""
    values = condition_values(event)
    for condition in conditions:
        key, expected = condition["LookupConditionKey"], condition["LookupConditionValue"]
        actual = {"true" if value is True else "false" if value is False else str(value)
                  for value in values.get(key, []) if value is not None}
        if expected not in actual:
            return False
    return True


def lookup(args: argparse.Namespace, window: dict) -> dict:
    """Check the account, fetch pages, and restrict events to the requested time range."""
    identity = run_ve("sts", "GetCallerIdentity").get("Result", {})
    if str(identity.get("AccountId")) != args.expected_account_id:
        raise QueryError("AccountMismatch", f"Expected account {args.expected_account_id}, got {identity.get('AccountId')}.")
    conditions = []
    keys = set()
    for value in args.condition:
        key, separator, item = value.partition("=")
        if not separator or key not in CONDITIONS or not item or key in keys:
            raise QueryError("InvalidCondition", "Use one supported Key=Value condition per key; query event names separately.")
        keys.add(key)
        conditions.append({"LookupConditionKey": key, "LookupConditionValue": item})
    body = {"StartTime": window["StartTime"], "EndTime": window["EndTime"],
            "MaxResults": args.max_results, "LookupConditions": conditions}
    events, request_ids = [], []
    token = ""
    for page in range(1, args.max_pages + 1):
        response = run_ve("cloudtrail", "LookupEvents", {**body, **({"NextToken": token} if token else {})})
        data = response.get("Result")
        if not isinstance(data, dict) or not isinstance(data.get("Trails"), list):
            raise QueryError("InvalidResponse", "LookupEvents must return Result.Trails; a missing field is not an empty result.")
        request_id = response.get("ResponseMetadata", {}).get("RequestId")
        if request_id:
            request_ids.append(request_id)
        for event in data["Trails"]:
            time = int(parse_time(event["EventTime"]).timestamp())
            if window["StartTime"] <= time <= window["EndTime"]:
                decoded = decode_detail(event)
                # The API or mock can return records outside the requested
                # conditions; keep only events that satisfy every condition.
                if not matches_conditions(decoded, conditions):
                    continue
                if not args.match_target or args.match_target in json.dumps(decoded, ensure_ascii=False):
                    events.append(decoded)
        token = data.get("NextToken") or ""
        if not token:
            break
    return {"Status": "partial" if token else "ok", "AccountId": args.expected_account_id,
            "CallerIdentity": identity, "Window": window, "Conditions": conditions,
            "Pages": page, "Complete": not bool(token), "NextToken": token,
            "RequestIds": request_ids, "Count": len(events), "Events": events}


def build_parser() -> argparse.ArgumentParser:
    """Expose fixed-window discovery and read-only event lookup commands."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("window", "lookup"):
        command = commands.add_parser(name)
        choice = command.add_mutually_exclusive_group()
        choice.add_argument("--start-time")
        choice.add_argument("--period", choices=["yesterday-night"])
        choice.add_argument("--lookback-hours", type=int, default=72)
        command.add_argument("--end-time")
        command.add_argument("--now", help="Use a previously read UTC time to keep subsequent queries fixed.")
        if name == "lookup":
            command.add_argument("--expected-account-id", required=True)
            command.add_argument("--condition", action="append", default=[])
            command.add_argument("--match-target", help="Filter parsed event details for the known target identifier.")
            command.add_argument("--max-results", type=int, choices=range(1, 101), default=100)
            command.add_argument("--max-pages", type=int, default=50)
    return parser


def main() -> int:
    """Print structured query evidence or a distinct failure result."""
    args = build_parser().parse_args()
    try:
        now = parse_time(args.now) if args.now else datetime.now(UTC)
        window = resolve_window(args, now)
        if args.command == "lookup" and args.max_pages < 1:
            raise QueryError("InvalidPageLimit", "max-pages must be positive.")
        result = lookup(args, window) if args.command == "lookup" else window
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return 0
    except QueryError as exc:
        print(json.dumps({"Status": "failed", "Error": {"Code": exc.code, "Message": str(exc)}}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
