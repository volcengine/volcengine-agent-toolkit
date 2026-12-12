# SPDX-License-Identifier: MIT
"""Inspect saved Cloud Assistant responses without querying or resubmitting tasks."""
import argparse
import base64
import json
from pathlib import Path


def inspect(pages, instance):
    rows = []
    totals = []
    for page in pages:
        if page.get("ResponseMetadata", {}).get("Error"):
            raise ValueError("API error; inspect saved response")
        result = page["Result"]
        items = result["InvocationResults"]
        if not isinstance(items, list) or not all(isinstance(row, dict) for row in items):
            raise ValueError("Invalid InvocationResults")
        rows.extend(items)
        if "TotalCount" in result:
            count = result["TotalCount"]
            if type(count) is not int or count < 0:
                raise ValueError("Invalid TotalCount")
            totals.append(count)
    if totals and (len(set(totals)) != 1 or len(rows) != totals[0]):
        raise ValueError("Incomplete or inconsistent pages; inspect saved pagination")
    matches = [row for row in rows if row.get("InstanceId") == instance]
    if len(matches) != 1:
        raise ValueError("Target missing or ambiguous; inspect saved response")
    row = matches[0]
    status = row.get("InvocationResultStatus")
    if status in ("Pending", "Running"):
        return {"action": "continue", "status": status}, None
    if status not in ("Success", "Failed", "Timeout"):
        raise ValueError("Missing or unknown InvocationResultStatus")
    if status == "Success" and type(row.get("ExitCode")) is not int:
        raise ValueError("Missing or invalid ExitCode")
    output = row.get("Output")
    decoded = None if output is None else base64.b64decode(output, validate=True)
    return {
        "action": "complete", "status": status, "exit_code": row.get("ExitCode"),
        "output_available": output is not None,
    }, decoded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diag-dir", type=Path, required=True)
    parser.add_argument("--instance-id", required=True)
    parser.add_argument("--responses", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        if not args.diag_dir.is_absolute() or not args.diag_dir.is_dir():
            raise ValueError("Existing absolute diagnostic directory required")
        if not args.instance_id:
            raise ValueError("Instance ID required")
        paths = args.responses or [args.diag_dir / "invocation-results.json"]
        if not all(path.is_absolute() for path in paths):
            raise ValueError("Absolute response paths required")
        result, output = inspect([json.loads(path.read_text()) for path in paths],
                                 args.instance_id)
        if output is not None:
            (args.diag_dir / "probe-output.log").write_bytes(output)
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # Do not print raw response data, paths, output, or API error details.
        print(json.dumps({"action": "inspect_saved_response",
                          "error": "Response, target, pagination or output validation failed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
