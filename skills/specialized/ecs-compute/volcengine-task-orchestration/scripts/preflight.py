#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the CLI and authenticated identity without emitting identity values."""

import argparse
import json
import os
import re
import subprocess


def check(region, environment):
    result = {"status": "blocked", "scope": "cli_and_identity_only"}
    if not isinstance(region, str) or not re.fullmatch(r"[a-z][a-z0-9-]+", region):
        return dict(result, reason="explicit_region_required")
    if (environment.get("VE_CALLER_TYPE") != "ai_agent"
            or environment.get("VE_SKILL_NAME") != "volcengine-task-orchestration"
            or not environment.get("VE_CALLER_NAME", "").strip()):
        return dict(result, reason="caller_identity_missing_or_invalid")
    try:
        response = subprocess.run(["ve", "version"], capture_output=True, text=True, timeout=10,
                                  env={**os.environ, **environment})
        match = re.search(r"(?<!\d)(\d+)\.(\d+)\.(\d+)", response.stdout)
        if response.returncode or not match or tuple(map(int, match.groups())) < (1, 1, 11):
            return dict(result, reason="cli_version_unverified_or_unsupported")
        response = subprocess.run(["ve", "sts", "GetCallerIdentity", "--region", region],
                                  capture_output=True, text=True, timeout=10,
                                  env={**os.environ, **environment})
        if response.returncode:
            return dict(result, reason="identity_query_failed")
        payload = json.loads(response.stdout)
        metadata = payload.get("ResponseMetadata", {})
        identity = payload.get("Result")
        if (not isinstance(metadata, dict) or metadata.get("Error")
                or not isinstance(identity, dict)
                or not isinstance(identity.get("AccountId"), str) or not identity["AccountId"]):
            return dict(result, reason="identity_unverified")
    except (OSError, subprocess.TimeoutExpired, ValueError, AttributeError):
        return dict(result, reason="preflight_failed")
    return {"status": "ready", "scope": "cli_and_identity_only",
            "note": "Does not verify resource ownership, product permissions, region reachability or write authorization."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", required=True)
    args = parser.parse_args()
    result = check(args.region, os.environ)
    print(json.dumps(result))
    raise SystemExit(0 if result["status"] == "ready" else 2)


if __name__ == "__main__":
    main()
