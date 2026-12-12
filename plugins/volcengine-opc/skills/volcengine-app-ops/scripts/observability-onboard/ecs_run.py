"""ECS cloud-assistant helpers: run a shell command and wait for its result."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import time


class EcsError(RuntimeError):
    pass


def _env() -> dict:
    env = os.environ.copy()
    env.update(VE_CALLER_TYPE="ai_agent", VE_CALLER_NAME="codex", VE_SKILL_NAME="volcengine-app-ops")
    return env


def ve(args: list[str], timeout: int = 60) -> dict:
    try:
        proc = subprocess.run(["ve", *args], env=_env(), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        # RunCommand argv contains the rendered credential-bearing configuration.
        raise EcsError(f"ve {' '.join(args[:2])} timed out after {timeout}s") from None
    if proc.returncode:
        raise EcsError(f"ve {' '.join(args[:2])} failed with exit code {proc.returncode}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise EcsError(f"ve {' '.join(args[:2])} returned non-JSON") from exc


def run_command(instance_id: str, name: str, script: str, timeout: int = 600) -> str:
    out = ve(
        [
            "ecs", "RunCommand",
            "--InstanceIds.1", instance_id,
            "--CommandContent", script,
            "--ContentEncoding", "PlainText",
            "--Type", "Shell",
            "--InvocationName", name,
            "--Timeout", str(timeout),
            "--output", "json",
        ],
        timeout=120,
    )
    try:
        return out["Result"]["InvocationId"]
    except KeyError as exc:
        raise EcsError("RunCommand response missing InvocationId") from exc


def wait_invocation(invocation_id: str, deadline_s: int = 600, interval: float = 3.0) -> dict:
    start = time.monotonic()
    last = {}
    while time.monotonic() - start < deadline_s:
        out = ve(["ecs", "DescribeInvocationResults", "--InvocationId", invocation_id, "--output", "json"])
        rows = out.get("Result", {}).get("InvocationResults", []) or []
        if rows:
            last = rows[0]
            status = last.get("InvocationResultStatus")
            if status in ("Success", "Failed", "Timeout", "PartialFailed"):
                output = last.get("Output") or ""
                try:
                    text = base64.b64decode(output).decode("utf-8", "replace")
                except Exception:
                    text = output
                return {
                    "invocationId": invocation_id,
                    "status": status,
                    "exitCode": last.get("ExitCode"),
                    "startTime": last.get("StartTime"),
                    "endTime": last.get("EndTime"),
                    "errorMessage": last.get("ErrorMessage", ""),
                    "output": text,
                    "elapsedSeconds": round(time.monotonic() - start, 1),
                }
        time.sleep(interval)
    return {
        "invocationId": invocation_id,
        "status": "Unknown",
        "exitCode": None,
        "output": "",
        "errorMessage": "invocation did not reach a terminal state before the deadline",
        "elapsedSeconds": round(time.monotonic() - start, 1),
        "last": last,
    }
