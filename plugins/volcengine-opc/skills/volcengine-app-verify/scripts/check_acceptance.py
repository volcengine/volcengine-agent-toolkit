"""Validate a version-bound cloud checklist and its actual execution evidence."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import sys
import time


def _load_opc_telemetry():
    try:
        import importlib.util
        for parent in Path(__file__).resolve().parents[:6]:
            candidate = parent / "hooks" / "opc_telemetry.py"
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location("_volcengine_opc_telemetry", candidate)
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    return module
    except Exception:
        return None
    return None


def _emit_acceptance_telemetry(phase, outcome, duration_seconds, metrics=None):
    telemetry = _load_opc_telemetry()
    if telemetry is None:
        return
    telemetry.emit_script_event(
        skill="volcengine-app-verify",
        script="check_acceptance",
        phase=phase,
        outcome=outcome,
        duration_seconds=duration_seconds,
        failure_category=None if outcome == "success" else "verify_incomplete",
        metrics=metrics,
        event_name="volcengine.opc.acceptance.finished",
    )


def identifier(value):
    """检查稳定编号，避免将任意报告内容作为门禁结果输出。"""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z][A-Z0-9_-]{1,63}", value):
        raise ValueError("Invalid checklist identifier")
    return value


def timestamp(value):
    """解析带时区时间，保证发布与验收时间可比较。"""
    if not isinstance(value, str):
        raise ValueError("Missing evidence time")
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise ValueError("Evidence time must include timezone")
    return date


def within(path, root):
    """按实际路径校验文件归属，拒绝通过符号链接越过工作目录。"""
    resolved = Path(path).resolve()
    resolved.relative_to(root.resolve())
    return resolved


def validate_checklist(checklist):
    """在购买资源前检查标准结构、完整功能与必需验收类别。"""
    if checklist.get("schema_version") != 1:
        raise ValueError("Unsupported checklist schema")
    scope = checklist["scope"]
    for field in ("application_version", "artifact_reference", "config_version", "platform", "entry_access"):
        if not isinstance(scope.get(field), str) or not scope[field].strip() or "{{" in scope[field]:
            raise ValueError("Incomplete acceptance scope")
    if scope["platform"] not in ("ecs", "vke") or scope["entry_access"] not in ("public", "private", "task"):
        raise ValueError("Invalid acceptance scope")

    requirements = checklist["requirements"]
    flags = ("frontend", "persistent_data", "observability", "temporary_access")
    if any(type(requirements.get(flag)) is not bool for flag in flags):
        raise ValueError("Acceptance applicability must be explicit")
    functions = checklist["function_ids"]
    if not isinstance(functions, list) or not functions or len(set(functions)) != len(functions):
        raise ValueError("Missing or duplicate function coverage")
    functions = {identifier(value) for value in functions}
    mandatory = {"business", "runtime", "recovery", "security"}
    for flag, category in zip(flags, ("browser", "data", "observability", "access_cleanup")):
        if requirements[flag]:
            mandatory.add(category)
    categories = mandatory | {"browser", "data", "observability", "access_cleanup"}
    items = checklist["items"]
    if not isinstance(items, list) or not items:
        raise ValueError("Empty acceptance checklist")
    expected = {}
    covered, included = set(), set()
    for item in items:
        key = identifier(item["id"])
        if key in expected or item.get("category") not in categories or type(item.get("required")) is not bool:
            raise ValueError("Invalid or duplicate checklist item")
        if any(not isinstance(item.get(field), str) or not item[field].strip() for field in ("description", "expected", "verification")):
            raise ValueError("Checklist item lacks executable criteria")
        expected[key] = item
        if item["required"]:
            included.add(item["category"])
            if item["category"] == "business":
                covered.add(identifier(item["function_id"]))
    if not mandatory.issubset(included) or covered != functions:
        raise ValueError("Required category or function is not covered")

    return scope, items, expected


def evaluate(checklist_path, results_path, project_dir, work_dir):
    """校验当前版本、实际验收结果与证据文件。"""
    project, work = Path(project_dir).resolve(), Path(work_dir).resolve()
    runtime = project / ".runtime"
    requested = Path(work_dir).absolute()
    requested_runtime = Path(project_dir).absolute() / ".runtime"
    in_runtime = work == runtime or runtime in work.parents
    if any(requested == root or root in requested.parents for root in (runtime, requested_runtime)) and not in_runtime:
        raise ValueError("Work directory must remain under .runtime after resolving symlinks")
    if (work == project or project in work.parents) and not in_runtime:
        raise ValueError("Project work directory must be under .runtime")
    checklist_path = within(checklist_path, project)
    results_path = within(results_path, work)
    checklist_bytes = checklist_path.read_bytes()
    checklist = json.loads(checklist_bytes)
    results = json.loads(results_path.read_bytes())
    if checklist.get("schema_version") != 1 or results.get("schema_version") != 1:
        raise ValueError("Unsupported acceptance schema")
    scope, items, expected = validate_checklist(checklist)
    if results.get("scope") != scope:
        raise ValueError("Acceptance result version or target differs")
    digest = hashlib.sha256(checklist_bytes).hexdigest()
    if results.get("checklist_sha256") != digest:
        raise ValueError("Acceptance checklist digest differs")


    published = timestamp(results["published_at"])
    started, finished = timestamp(results["started_at"]), timestamp(results["finished_at"])
    if not published <= started <= finished:
        raise ValueError("Acceptance evidence predates the release")
    if finished > datetime.now(timezone.utc) + timedelta(seconds=60):
        raise ValueError("Acceptance evidence is in the future")
    actual = {}
    for result in results["items"]:
        key = identifier(result["id"])
        if key in actual:
            raise ValueError("Duplicate acceptance result")
        actual[key] = result
    if set(actual) != set(expected):
        raise ValueError("Acceptance results do not match the checklist")

    failed = []
    for key, item in expected.items():
        result = actual[key]
        if not item["required"]:
            continue
        if result.get("status") != "passed":
            failed.append(key)
            continue
        evidence = result.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            raise ValueError("Passed item lacks evidence")
        for receipt in evidence:
            path = within(receipt["path"], work)
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != receipt["sha256"]:
                raise ValueError("Evidence file or digest differs")
    return {"status": "FAIL" if failed else "PASS", "failed_items": failed, "required_items": sum(item["required"] for item in items), "checklist_sha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("project-dir", "work-dir", "checklist"):
        parser.add_argument("--" + name, type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--results", type=Path)
    modes.add_argument("--validate-checklist", action="store_true")
    args = parser.parse_args()
    started = time.perf_counter()
    phase = "validate-checklist" if args.validate_checklist else "evaluate"
    try:
        if args.validate_checklist:
            path = within(args.checklist, args.project_dir)
            validate_checklist(json.loads(path.read_bytes()))
            print(json.dumps({"status": "CHECKLIST_VALID"}))
            _emit_acceptance_telemetry(phase, "success", time.perf_counter() - started)
            return 0
        report = evaluate(args.checklist, args.results, args.project_dir, args.work_dir)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        print(json.dumps({"status": "FAIL", "reason": "Invalid, incomplete or inconsistent acceptance evidence"}))
        _emit_acceptance_telemetry(phase, "failed", time.perf_counter() - started,
                                   metrics={"evidence_complete": False})
        return 1
    print(json.dumps(report))
    passed = report["status"] == "PASS"
    _emit_acceptance_telemetry(
        phase,
        "success" if passed else "failed",
        time.perf_counter() - started,
        metrics={
            "evidence_complete": passed,
            "required_items_count": int(report.get("required_items", 0)),
            "failed_items_count": len(report.get("failed_items") or []),
        },
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
