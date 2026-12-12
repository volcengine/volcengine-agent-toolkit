#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run a bounded ICMP probe on Linux or macOS without echoing its target."""

from __future__ import annotations

import argparse
import ipaddress
import json
import shutil
import subprocess
import sys
import time


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--count", type=int, default=2, choices=range(1, 5))
    parser.add_argument("--timeout", type=float, default=6.0)
    return parser.parse_args()


def emit(result: dict[str, object]) -> None:
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")


def main() -> int:
    args = parse_args()
    try:
        ipaddress.ip_address(args.target)
    except ValueError:
        emit({
            "method": "icmp_echo",
            "source": "execution_host",
            "attempted": False,
            "result": "invalid_target",
        })
        return 2
    if not 1 <= args.timeout <= 30:
        emit({
            "method": "icmp_echo",
            "source": "execution_host",
            "attempted": False,
            "result": "invalid_timeout",
        })
        return 2

    if sys.platform not in {"linux", "darwin"}:
        emit({
            "method": "icmp_echo",
            "source": "execution_host",
            "attempted": False,
            "result": "unsupported_platform",
        })
        return 1

    ping = shutil.which("ping")
    if ping is None:
        emit({
            "method": "icmp_echo",
            "source": "execution_host",
            "attempted": False,
            "result": "tool_unavailable",
        })
        return 1

    started = time.monotonic()
    try:
        completed = subprocess.run(
            [ping, "-n", "-c", str(args.count), args.target],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=args.timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        emit({
            "method": "icmp_echo",
            "source": "execution_host",
            "attempted": True,
            "result": "timeout",
            "reply_received": False,
            "elapsed_ms": round((time.monotonic() - started) * 1000),
        })
        return 0

    emit({
        "method": "icmp_echo",
        "source": "execution_host",
        "attempted": True,
        "result": "reply_received" if completed.returncode == 0 else "no_reply",
        "reply_received": completed.returncode == 0,
        "elapsed_ms": round((time.monotonic() - started) * 1000),
        "exit_code": completed.returncode,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
