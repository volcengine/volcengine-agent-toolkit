#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate identity and deadline consistency in supplied observation records."""

import argparse
import json
from datetime import datetime
from pathlib import Path


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return parsed


def validate(document):
    result = {
        "valid": False,
        "validation_scope": "submitted_record_consistency",
        "semantic_verified": False,
        "window_result": "not_observed",
        "eligible_matches": 0,
        "late_matches": 0,
        "errors": [],
        "note": "No source fetch or completeness proof; not_observed does not prove timeout or failure.",
    }
    if not isinstance(document, dict):
        result["errors"].append("document must be an object")
        return result
    try:
        target = document["target"]
        if not isinstance(target, dict) or not target or any(
            not isinstance(value, str) or not value.strip() for value in target.values()
        ):
            raise ValueError("target must contain nonempty identity strings")
        if not target.get("instance_id") or not target.get("project"):
            raise ValueError("target requires project and instance_id")
        action_at = timestamp(document["action_at"])
        deadline = timestamp(document["deadline"])
        if deadline <= action_at:
            raise ValueError("deadline must be later than action_at")
        observations = document["observations"]
        if not isinstance(observations, list):
            raise ValueError("observations must be an array")
    except (KeyError, ValueError, TypeError):
        result["errors"].append("invalid target, action_at, deadline or observations")
        return result
    for index, observation in enumerate(observations):
        try:
            if not isinstance(observation, dict) or observation.get("target") != target:
                raise ValueError("target mismatch")
            kind = observation["kind"]
            if kind not in {"live", "postcheck"}:
                raise ValueError("unknown source kind")
            observed_at = timestamp(observation["observed_at"])
            sample_at = timestamp(observation["sample_at"])
            if sample_at > observed_at or observed_at < action_at:
                raise ValueError("invalid observation chronology")
            evidence_ref = observation["evidence_ref"]
            if not isinstance(evidence_ref, str) or not evidence_ref.strip():
                raise ValueError("missing evidence reference")
            status = observation["status"]
            if status not in {"ok", "query_failed", "no_data"}:
                raise ValueError("invalid status")
            condition = observation["condition_met"]
            if condition is not None and type(condition) is not bool:
                raise ValueError("condition_met must be boolean or null")
            if status != "ok" and condition is not None:
                raise ValueError("failed or empty query cannot supply condition")
            matched = status == "ok" and condition is True and action_at < sample_at <= deadline
            if matched and kind == "live" and observed_at <= deadline:
                result["eligible_matches"] += 1
            elif matched and observed_at > deadline:
                result["late_matches"] += 1
        except (KeyError, ValueError, TypeError):
            result["errors"].append(f"invalid observation at index {index}")
    result["valid"] = not result["errors"]
    if result["valid"] and result["eligible_matches"]:
        result["window_result"] = "condition_observed"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        document = json.loads(args.input.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        parser.exit(2, "unable to read observation JSON\n")
    result = validate(document)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
