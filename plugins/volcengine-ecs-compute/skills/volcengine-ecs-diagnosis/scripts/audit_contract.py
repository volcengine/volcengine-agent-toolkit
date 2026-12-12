#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build and validate scoped CloudTrail requests using explicit zoned times."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


FIELDS = {"StartTime", "EndTime", "MaxResults", "NextToken", "LookupConditions"}
CONDITIONS = {
    "EventID", "RequestID", "EventSource", "EventName", "ApiVersion", "ReadOnly",
    "IdentityType", "IdentityName", "AccessKeyID", "Region", "ResourceType",
    "ResourceID", "ErrorCode", "SourceIPAddress",
}


def parse_time(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("explicit timezone required")
    return parsed.astimezone(timezone.utc)


def build_request(start, end, resource_id):
    start_time, end_time = parse_time(start), parse_time(end)
    if start_time >= end_time or not isinstance(resource_id, str) or not resource_id.strip():
        raise ValueError("ordered time window and exact resource required")
    return {
        "StartTime": int(start_time.timestamp()), "EndTime": int(end_time.timestamp()),
        "MaxResults": 50,
        "LookupConditions": [{"LookupConditionKey": "ResourceID", "LookupConditionValue": resource_id}],
    }


def validate_request(command, context):
    request = {}
    body = None
    position = 3
    while position < len(command):
        option = command[position]
        if position + 1 >= len(command):
            raise ValueError("flag value missing")
        value = command[position + 1]
        if option in {"--region", "--Region"}:
            if context.get("region") and value != context["region"]:
                raise ValueError("region differs from context")
        elif option == "--body":
            if body is not None:
                raise ValueError("duplicate body")
            body = json.loads(value)
        elif option.startswith("--") and option[2:] in FIELDS:
            field = option[2:]
            if field in request:
                raise ValueError("duplicate parameter")
            request[field] = json.loads(value) if field == "LookupConditions" else value
        else:
            raise ValueError("unsupported audit parameter")
        position += 2
    if body is not None:
        if request or not isinstance(body, dict):
            raise ValueError("body and parameter forms cannot be mixed")
        request = body
    if set(request) - FIELDS or not {"StartTime", "EndTime"} <= set(request):
        raise ValueError("explicit audit window required")
    for field in ("StartTime", "EndTime", "MaxResults"):
        if field in request:
            value = request[field]
            if isinstance(value, bool) or not str(value).isdigit():
                raise ValueError("integer audit parameter required")
            request[field] = int(value)
    if request["StartTime"] >= request["EndTime"]:
        raise ValueError("invalid audit window")
    window = context.get("audit_window")
    if window:
        expected = (int(parse_time(window["start"]).timestamp()), int(parse_time(window["end"]).timestamp()))
        if (request["StartTime"], request["EndTime"]) != expected:
            raise ValueError("audit window differs from context")
    conditions = request.get("LookupConditions", [])
    if not isinstance(conditions, list):
        raise ValueError("conditions must be an array")
    for condition in conditions:
        if not isinstance(condition, dict) or set(condition) != {"LookupConditionKey", "LookupConditionValue"}:
            raise ValueError("invalid condition")
        if condition["LookupConditionKey"] not in CONDITIONS or not isinstance(condition["LookupConditionValue"], str):
            raise ValueError("unsupported condition")
        if window and window.get("resource_id") and condition["LookupConditionKey"] == "ResourceID":
            if condition["LookupConditionValue"] != window["resource_id"]:
                raise ValueError("audit resource differs from context")
    if window and window.get("resource_id"):
        if not any(condition["LookupConditionKey"] == "ResourceID" and
                   condition["LookupConditionValue"] == window["resource_id"] for condition in conditions):
            raise ValueError("exact resource filter required")
    return request


def validate_response(response, request):
    result = response.get("Result")
    if not isinstance(result, dict) or not isinstance(result.get("Trails"), list):
        raise ValueError("audit result missing")
    for event in result["Trails"]:
        if not isinstance(event, dict) or not isinstance(event.get("EventTime"), str):
            raise ValueError("event time missing")
        epoch = parse_time(event["EventTime"]).timestamp()
        if not request["StartTime"] <= epoch <= request["EndTime"]:
            raise ValueError("event outside requested window")
        for condition in request.get("LookupConditions", []):
            key, value = condition["LookupConditionKey"], condition["LookupConditionValue"]
            if key == "ResourceID":
                resources = event.get("RelatedResources")
                if not isinstance(resources, list) or not any(
                    isinstance(resource, dict) and resource.get("ResourceID") == value
                    for resource in resources
                ):
                    raise ValueError("event resource does not match request")
            elif key == "EventName" and event.get("EventName") != value:
                raise ValueError("event action does not match request")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--resource-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        request = build_request(args.start, args.end, args.resource_id)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(request, stream, ensure_ascii=False, indent=2)
    except (ValueError, OSError):
        parser.exit(2, "Invalid audit window/resource or existing output; no request emitted.\n")
    print(json.dumps({"request": str(args.output), "start": args.start, "end": args.end}))


if __name__ == "__main__":
    main()
