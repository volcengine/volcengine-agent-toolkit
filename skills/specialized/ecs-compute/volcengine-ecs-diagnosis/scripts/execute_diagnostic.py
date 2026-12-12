#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Record one diagnostic command without shell evaluation or write authorization."""

import argparse
import json
import os
import subprocess
import sys
import fcntl
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_contract import validate_request, validate_response


READ_ACTIONS = {
    ("ecs", "DescribeInstances"),
    ("ecs", "DescribeCloudAssistantStatus"),
    ("ecs", "DescribeSystemEvents"),
    ("storageebs", "DescribeVolumes"),
    ("storageebs", "DescribeSnapshots"),
    ("cloudtrail", "LookupEvents"),
    ("cloudmonitor", "GetMetricData"),
    ("cloudmonitor", "ListRules"),
    ("cloudmonitor", "ListRulesByIds"),
    ("resourcecenter", "SearchResources"),
    ("vpc", "DescribeSecurityGroupAttributes"),
}


def normalize_command(command):
    if isinstance(command, list) and len(command) >= 5 and command[0] == "ve" and command[1] in {"--region", "--Region"}:
        return ["ve", command[3], command[4], command[1], command[2], *command[5:]]
    return command


def validate_command(command):
    command = normalize_command(command)
    if not isinstance(command, list) or not command or not all(isinstance(item, str) for item in command):
        raise ValueError("command must be a nonempty string array")
    if command[0] == "ve":
        if len(command) < 3 or tuple(command[1:3]) not in READ_ACTIONS:
            raise ValueError("action not in the diagnostic read allowlist")
        forbidden = {
            "--profile", "--endpoint", "--force", "--method", "--password",
            "--access-key", "--secret-key", "--token", "--session-token",
        }
        if any(item.lower().split("=", 1)[0] in forbidden for item in command[3:]):
            raise ValueError("identity, endpoint or credential override not permitted")
    elif command[0] == "curl":
        urls = [item for item in command[1:] if item.startswith(("http://", "https://"))]
        if len(urls) != 1:
            raise ValueError("one explicit public non-secret probe URL required")
        url = urlsplit(urls[0])
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("credential or signed URL not permitted")
        if command[1:] != [urls[0]]:
            raise ValueError("curl accepts only URL; bounded read probe flags are supplied internally")
    else:
        raise ValueError("only listed ve reads or bounded curl supported")


def execute(context, command, receipt, timeout):
    if not isinstance(context, dict):
        raise ValueError("context must be an object")
    if not context.get("artifact_dir"):
        return execute_serial(context, command, receipt, timeout)
    directory = Path(context["artifact_dir"])
    with (directory / "execution.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("context busy; serial execution required")
        try:
            return execute_serial(context, command, receipt, timeout)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def execute_serial(context, command, receipt, timeout):
    requested_command = command
    command = normalize_command(command)
    validate_command(command)
    if not isinstance(context, dict) or not context.get("caller_name"):
        raise ValueError("verified host context required")
    if not 1 <= timeout <= 30:
        raise ValueError("timeout must be 1..30 seconds")
    audit_request = validate_request(command, context) if command[:3] == ["ve", "cloudtrail", "LookupEvents"] else None
    receipt = Path(receipt)
    stop_path = Path(context["artifact_dir"]) / "denied-actions.json" if context.get("artifact_dir") else None
    action_key = "/".join(command[1:3]) if command[0] == "ve" else None
    if stop_path and stop_path.exists():
        stopped = json.loads(stop_path.read_text())
        if action_key in stopped:
            raise ValueError("action previously denied in this context; no automatic retry")
    if receipt.exists():
        raise FileExistsError("receipt already exists; use a new receipt path")
    receipt.parent.mkdir(parents=True, exist_ok=True)
    with receipt.open("x", encoding="utf-8") as stream:
        json.dump({"status": "started", "started_at": datetime.now(timezone.utc).isoformat(),
                   "command": command, "caller_name": context["caller_name"]}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    environment = {
        **os.environ,
        "VE_CALLER_TYPE": "ai_agent",
        "VE_CALLER_NAME": context["caller_name"],
        "VE_SKILL_NAME": "volcengine-ecs-diagnosis",
    }
    actual = command
    if command[0] == "curl":
        actual = ["curl", "--silent", "--show-error", "--connect-timeout", "3",
                  "--max-time", str(timeout), "--write-out", "\nHTTP_CODE=%{http_code}\n", command[1]]
    try:
        completed = subprocess.run(actual, env=environment, capture_output=True, text=True,
                                   timeout=timeout, check=False)
        result = {"exit_code": completed.returncode, "stdout": completed.stdout,
                  "stderr": completed.stderr, "status": "ok" if completed.returncode == 0 else "command_failed"}
        if command[0] == "ve":
            try:
                response = json.loads(completed.stdout)
                if not isinstance(response, dict):
                    result["status"] = "invalid_response"
                elif response.get("ResponseMetadata", {}).get("Error"):
                    result["status"] = "api_error"
                    error = response["ResponseMetadata"]["Error"]
                    if stop_path and isinstance(error, dict) and error.get("Code") == "AccessDenied":
                        stopped = json.loads(stop_path.read_text()) if stop_path.exists() else {}
                        stopped[action_key] = {"code": "AccessDenied", "receipt": str(receipt)}
                        temporary_stop = stop_path.with_suffix(".partial")
                        temporary_stop.write_text(json.dumps(stopped))
                        temporary_stop.replace(stop_path)
                elif audit_request:
                    try:
                        validate_response(response, audit_request)
                    except ValueError:
                        result["status"] = "audit_scope_mismatch"
            except (ValueError, AttributeError, TypeError):
                result["status"] = "invalid_response"
    except subprocess.TimeoutExpired:
        result = {"exit_code": 124, "stdout": "", "stderr": "bounded command timeout", "status": "timeout"}
    except OSError:
        result = {"exit_code": 127, "stdout": "", "stderr": "command could not be started", "status": "launch_failed"}
    result["finished_at"] = datetime.now(timezone.utc).isoformat()
    result["command"] = command
    result["requested_command"] = requested_command
    result["caller_name"] = context["caller_name"]
    result["validation_scope"] = "command_receipt_only"
    temporary = receipt.with_suffix(receipt.suffix + ".partial")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(receipt)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        result = execute(json.loads(args.context.read_text()), command, args.receipt, args.timeout)
    except ValueError as error:
        parser.exit(2, str(error) + "; inspect before retry\n")
    except OSError:
        parser.exit(2, "unavailable context or receipt path; preserve evidence and inspect before retry\n")
    print(json.dumps({"status": result["status"], "exit_code": result["exit_code"],
                      "receipt": str(args.receipt), "note": "Inspect permitted fields locally; raw output is not printed."}))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
