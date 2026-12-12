#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Record a bounded resume inventory without resolving an unknown write intent."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from query_inventory import scan


def contained(workspace, path):
    path = Path(path)
    resolved = path.resolve()
    if not resolved.is_relative_to(workspace) or path.is_symlink():
        raise ValueError("Path outside workspace or symlink")
    return resolved


def load(path):
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("Input exceeds limit")
    return json.loads(path.read_text())


def resume(workspace, task_path, contract_path, intent_id, environment):
    workspace = Path(workspace).resolve(strict=True)
    task_path = contained(workspace, task_path)
    contract_path = contained(workspace, contract_path)
    original_bytes = task_path.read_bytes()
    task = load(task_path)
    contract_bytes = contract_path.read_bytes()
    if len(contract_bytes) > 1024 * 1024:
        raise ValueError("Contract exceeds limit")
    contract = json.loads(contract_bytes)
    if not isinstance(task, dict) or not isinstance(task.get("steps"), list):
        raise ValueError("Invalid task")
    matches = [step for step in task["steps"] if isinstance(step, dict) and step.get("intent_id") == intent_id]
    if len(matches) != 1 or matches[0].get("status") != "unknown":
        raise ValueError("Exactly one unknown intent required")
    caller = environment.get("VE_CALLER_NAME", "")
    if not isinstance(caller, str) or not caller.strip():
        raise ValueError("Host identity required")
    events = task.get("logical_events", [])
    if not isinstance(events, list):
        raise ValueError("Invalid task event history")
    lock = task_path.with_name(task_path.name + ".resume.lock")
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    temporary_path = None
    try:
        os.close(descriptor)
        observation = scan(contract, task.get("region", ""), 100, 15)
        observed_at = datetime.now(timezone.utc).isoformat()
        evidence_directory = contained(workspace, workspace / ".volcengine" / "evidence")
        evidence_directory.mkdir(parents=True, exist_ok=True)
        evidence_path = evidence_directory / ("inventory-" + uuid.uuid4().hex + ".json")
        evidence = {"intent_id": intent_id, "observed_at": observed_at,
                    "caller_name": caller, "observation": observation,
                    "contract_sha256": hashlib.sha256(contract_bytes).hexdigest()}
        evidence_bytes = (json.dumps(evidence, ensure_ascii=False, indent=2) + "\n").encode()
        with evidence_path.open("xb") as stream:
            stream.write(evidence_bytes)
        if task_path.read_bytes() != original_bytes:
            raise ValueError("Task changed during observation; evidence retained")
        event = {"kind": "resume_inventory", "intent_id": intent_id, "observed_at": observed_at,
                 "caller_name": caller, "inventory_status": observation["status"],
                 "evidence_path": evidence_path.relative_to(workspace).as_posix(),
                 "evidence_sha256": hashlib.sha256(evidence_bytes).hexdigest()}
        task["logical_events"] = [*events, event]
        expected = (json.dumps(task, ensure_ascii=False, indent=2) + "\n").encode()
        with tempfile.NamedTemporaryFile(dir=task_path.parent, delete=False) as stream:
            temporary_path = Path(stream.name)
            stream.write(expected)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, task_path)
        temporary_path = None
        if task_path.read_bytes() != expected:
            raise ValueError("Task readback mismatch")
        return {"status": "unknown", "inventory_status": observation["status"],
                "safe_to_retry": False, "task_readback_verified": True,
                "resource_state": "unknown", "cost_state": "unknown",
                "retry_policy": "blocked_while_original_intent_unknown",
                "delivery_text": "原写请求仍未知；本次未执行云写操作不能排除原请求已创建资源、留下残留或产生费用。禁止重发创建，不得换新 ClientToken 绕过原请求的幂等保护；需补原请求和产品证据。",
                "task_path": str(task_path), "evidence_path": str(evidence_path),
                "note": "Original write intent remains unresolved; token, audit and visibility evidence still required."}
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--task", required=True, type=Path)
    parser.add_argument("--contract", required=True, type=Path)
    parser.add_argument("--intent-id", required=True)
    args = parser.parse_args()
    try:
        result = resume(args.workspace, args.task, args.contract, args.intent_id, os.environ)
    except (OSError, ValueError, KeyError, TypeError):
        parser.exit(2, "Resume observation not committed; inspect retained task/evidence, do not retry writes.\n")
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(2)


if __name__ == "__main__":
    main()
