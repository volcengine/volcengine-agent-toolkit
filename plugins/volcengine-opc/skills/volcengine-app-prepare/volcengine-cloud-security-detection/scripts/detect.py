#!/usr/bin/env python3
"""Run local code detection, retain snapshots and generate offline visual reports."""
import argparse
import ast
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from report import build_report, load_record
from evidence import inventory, regression_counts, sha256, test_sources
from runtime import run_process, scanner_environment, scanner_version

SKILL = Path(__file__).resolve().parents[1]


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def safe_source(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError("Missing source path")
    path = Path(value)
    path = (path if path.is_absolute() else root / path).resolve()
    path.relative_to(root)
    return path


def function_at(source, line):
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return ""
    functions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and node.lineno <= line <= (node.end_lineno or node.lineno)]
    return min(functions, key=lambda node: (node.end_lineno or node.lineno) - node.lineno).name if functions else ""


def run_tests(command, cwd, output, timeout=300):
    start = time.perf_counter()
    started = now()
    manifest = json.loads((output / "manifest.json").read_text())
    target = Path(manifest["target"])
    scope = (manifest.get("coverage") or {}).get("scope")
    before = inventory(target, scope)
    test_hashes = test_sources(command, cwd)
    with (output / "regression.log").open("w") as stream:
        try:
            result = run_process(command, cwd=str(cwd), stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
            code = result.returncode
        except subprocess.TimeoutExpired:
            stream.write(f"Regression timed out after {timeout} seconds; invocation stopped.\n")
            code = 124
        except (OSError, RuntimeError) as error:
            stream.write(str(error) + "\n")
            code = 127
    log = (output / "regression.log").read_text(encoding="utf-8", errors="replace")
    total, skipped, executed, framework = regression_counts(log)
    record = {"command": command, "cwd": str(cwd), "started_at_utc": started,
              "elapsed_seconds": round(time.perf_counter() - start, 3), "exit_code": code,
              "status": "failed" if code else "passed" if executed and executed > 0 else "insufficient",
              "test_count": total, "skipped_count": skipped, "executed_count": executed,
              "framework": framework, "log": log, "source_inventory": before,
              "test_source_sha256": test_hashes}
    if before != inventory(target, scope) or before != {k: v for k, v in (manifest.get("coverage") or {}).items() if k != "missing"}:
        record["status"] = "insufficient"
        record["reason"] = "Source inventory differs from scan or changed during regression"
    if test_sources(command, cwd) != test_hashes:
        record["status"] = "insufficient"
        record["reason"] = "Test sources changed during regression"
    write_json(output / "regression.json", record)
    manifest = json.loads((output / "manifest.json").read_text())
    for name in ("regression.json", "regression.log"):
        manifest.setdefault("evidence_sha256", {})[name] = sha256(output / name)
    write_json(output / "manifest.json", manifest)
    return record


def scan(target, output, semgrep, rules, baseline=None, syntax_python=None, purpose="project", scope=None,
         timeout=300, ca_bundle=None):
    target = target.resolve(strict=True)
    root = target if target.is_dir() else target.parent
    if not target.is_dir() and not target.is_file():
        raise ValueError("Target must be a source file or directory")
    output = output.resolve()
    if output == root or root in output.parents:
        raise ValueError("Keep scan output outside the target directory")
    rules = rules.resolve(strict=True)
    if not rules.is_file() or rules.suffix not in (".yaml", ".yml"):
        raise ValueError("Rules must be a local YAML file")
    baseline_record = load_record(baseline) if baseline else None
    candidates = inventory(target, scope)
    output.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(rules, output / "rules.yml")
    engine = shutil.which(semgrep) or semgrep
    runtime = {"directory": str(output / "runtime"), "ca_bundle": None}
    files = [str(root / relative) for relative in sorted(candidates["files"])]
    command = [engine, "scan", "--config", str(rules), "--oss-only", "--metrics=off",
               "--disable-version-check", "--disable-nosem", "--no-rewrite-rule-ids",
               "--strict", "--dataflow-traces", "--no-git-ignore",
               "--x-ignore-semgrepignore-files", "--scan-unknown-extensions", "--max-target-bytes", "0",
               "--json-output", str(output / "raw.json"),
               "--sarif-output", str(output / "results.sarif"), *files]
    errors, version = list(candidates["errors"]), ""
    started, start = now(), time.perf_counter()
    with (output / "stdout.log").open("w") as stdout, (output / "stderr.log").open("w") as stderr:
        try:
            if not files:
                raise RuntimeError("No candidate source files; scanner was not started")
            env, runtime = scanner_environment(output / "runtime", engine, ca_bundle)
            version_result, version = scanner_version(engine, output / "version.log", env, timeout=min(timeout, 15))
            if version_result.returncode:
                raise RuntimeError("Scanner version check failed; see version.log")
            code = run_process(command, cwd=output / "runtime", env=env, stdout=stdout,
                               stderr=stderr, timeout=timeout).returncode
        except subprocess.TimeoutExpired as error:
            message = f"Scanner invocation timed out after {error.timeout} seconds; process tree stopped"
            stderr.write(message + "\n")
            errors.append({"type": "execution", "message": message})
            code = 124
        except (OSError, ValueError, RuntimeError) as error:
            stderr.write(str(error) + "\n")
            errors.append({"type": "execution", "message": str(error)})
            code = 127
    elapsed = round(time.perf_counter() - start, 3)
    evidence = {}
    for filename in ("raw.json", "results.sarif"):
        try:
            value = json.loads((output / filename).read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("Expected a JSON object")
            evidence[filename] = value
        except (OSError, ValueError) as error:
            errors.append({"type": "evidence", "message": f"{filename}: {error}"})
            evidence[filename] = {}
    raw = evidence["raw.json"]
    errors.extend(raw.get("errors") or [])
    paths = raw.get("paths") or {}
    scanned, skipped = paths.get("scanned") or [], paths.get("skipped") or []
    scanned_relative = set()
    for value in scanned:
        try:
            scanned_relative.add(safe_source(root, value).relative_to(root).as_posix())
        except ValueError as error:
            errors.append({"type": "coverage", "message": str(error)})
    missing = sorted(set(candidates["files"]) - scanned_relative)
    if missing:
        errors.append({"type": "coverage", "message": "Candidate sources were not scanned", "files": missing})
    if inventory(target, scope) != candidates:
        errors.append({"type": "coverage", "message": "Source inventory changed during scan"})
    if raw.get("skipped_rules"):
        errors.append({"type": "coverage", "message": "Some detection rules were skipped",
                       "rules": raw["skipped_rules"]})
    findings, sources = [], {}
    matches = raw.get("results") or []
    requested = {item.get("path", "") for item in matches}
    if baseline_record:
        requested.update(item["file"] for item in baseline_record["summary"]["findings"])
    for value in sorted(requested):
        try:
            path = safe_source(root, value)
            relative = path.relative_to(root).as_posix()
            if not path.is_file():
                continue  # A baseline file may have been deleted.
            if path.stat().st_size > 1024 * 1024:
                raise ValueError("Source exceeds the 1 MiB snapshot limit")
            sources[relative] = path.read_bytes().decode("utf-8")
        except (OSError, ValueError) as error:
            errors.append({"type": "source", "message": f"{value}: {error}"})
    for match in matches:
        extra = match.get("extra") or {}
        try:
            file = safe_source(root, match.get("path")).relative_to(root).as_posix()
        except ValueError as error:
            errors.append({"type": "source", "message": str(error)})
            continue
        first, last = (match.get("start") or {}).get("line"), (match.get("end") or {}).get("line")
        source = sources.get(file, "")
        if not isinstance(first, int) or not isinstance(last, int) or not (0 < first <= last <= len(source.splitlines())):
            errors.append({"type": "source", "message": f"Cannot verify code location: {file}:{first}"})
        snippet = "\n".join(source.splitlines()[first - 1:last]) if isinstance(first, int) and isinstance(last, int) else ""
        findings.append({"rule_id": match.get("check_id", ""), "file": file,
                         "start_line": first, "end_line": last, "severity": extra.get("severity", "UNKNOWN"),
                         "message": extra.get("message", ""), "metadata": extra.get("metadata") or {},
                         "evidence": snippet, "function": function_at(source, first) if isinstance(first, int) else ""})
    hashes, python_files = {}, []
    for value in scanned:
        try:
            path = safe_source(root, value)
            hashes[path.relative_to(root).as_posix()] = digest(path)
            if path.suffix == ".py":
                python_files.append(str(path))
        except (OSError, ValueError) as error:
            errors.append({"type": "source", "message": f"{value}: {error}"})
    # The detection parser can recover malformed Python without returning an error.
    # Parse with the selected project interpreter; never execute or import target code.
    syntax_command = [syntax_python or sys.executable, "-c", (
        "import ast,json,pathlib,sys\n"
        "errors=[]\n"
        "for filename in json.load(sys.stdin):\n"
        " try:\n"
        "  ast.parse(pathlib.Path(filename).read_bytes(), filename=filename)\n"
        " except (SyntaxError,ValueError,OSError) as e:\n"
        "  errors.append({'type':'syntax','message':str(e),'file':filename})\n"
        "print(json.dumps(errors))\n"
    )]
    if python_files:
        try:
            checked = subprocess.run(syntax_command, input=json.dumps(python_files), text=True, capture_output=True)
            (output / "syntax.log").write_text(checked.stdout + checked.stderr, encoding="utf-8")
            if checked.returncode:
                raise ValueError("Python syntax check failed; see syntax.log")
            errors.extend(json.loads(checked.stdout))
        except (OSError, ValueError) as error:
            errors.append({"type": "syntax", "message": str(error)})
    sarif_count = sum(len(run.get("results") or []) for run in evidence["results.sarif"].get("runs") or [])
    complete = code == 0 and bool(scanned) and not errors and not skipped and sarif_count == len(findings)
    if not scanned:
        errors.append({"type": "coverage", "message": "No supported source files were scanned"})
    if sarif_count != len(findings):
        errors.append({"type": "evidence", "message": "JSON and SARIF finding counts differ"})
    manifest = {"schema_version": 2, "purpose": purpose, "started_at_utc": started, "target": str(target), "source_root": str(root),
                "engine": "Semgrep CE", "engine_version": version, "command": command,
                "runtime": runtime, "timeout_seconds": timeout,
                "rules_sha256": digest(rules),
                "rule_count": len(re.findall(r"^\s*-\s+id\s*:", rules.read_text(encoding="utf-8"), re.M)),
                "exit_code": code, "elapsed_seconds": elapsed, "scan_status": "completed" if complete else "incomplete",
                "scanned_paths": scanned, "skipped": skipped, "errors": errors, "source_sha256": hashes,
                "coverage": {**candidates, "missing": missing},
                "syntax_python": syntax_python or sys.executable}
    summary = {"scan_status": manifest["scan_status"], "finding_count": len(findings),
               "sarif_finding_count": sarif_count, "findings": findings}
    write_json(output / "manifest.json", manifest)
    write_json(output / "summary.json", summary)
    write_json(output / "sources.json", sources)
    manifest["evidence_sha256"] = {name: sha256(output / name) for name in
                                  ("rules.yml", "raw.json", "results.sarif", "summary.json", "sources.json")
                                  if (output / name).is_file()}
    write_json(output / "manifest.json", manifest)
    return complete


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    scanning = commands.add_parser("scan")
    scanning.add_argument("--target", type=Path, required=True)
    scanning.add_argument("--output", type=Path, required=True)
    scanning.add_argument("--baseline", type=Path)
    scanning.add_argument("--semgrep", default=os.environ.get("SEMGREP_BINARY", "semgrep"))
    scanning.add_argument("--rules", type=Path, default=SKILL / "assets/security-rules.yml")
    scanning.add_argument("--syntax-python", default=sys.executable, help="Project Python interpreter for syntax validation")
    scanning.add_argument("--scope", type=Path, help="JSON exclusions with reason and authorization_ref")
    scanning.add_argument("--ca-bundle", type=Path, help="Trusted CA file; otherwise use existing config or scanner certifi")
    scanning.add_argument("--timeout", type=int, default=300, help="Whole scanner invocation timeout in seconds")
    scanning.add_argument("--test-timeout", type=int, default=300, help="Regression invocation timeout in seconds")
    scanning.add_argument("--tests", nargs=argparse.REMAINDER)
    report = commands.add_parser("report")
    report.add_argument("--run", type=Path, required=True)
    report.add_argument("--baseline", type=Path)
    report.add_argument("--output", type=Path, required=True)
    demo = commands.add_parser("demo")
    demo.add_argument("--output", type=Path, required=True)
    demo.add_argument("--semgrep", default=os.environ.get("SEMGREP_BINARY", "semgrep"))
    demo.add_argument("--python", default=sys.executable)
    demo.add_argument("--ca-bundle", type=Path)
    demo.add_argument("--timeout", type=int, default=300)
    demo.add_argument("--test-timeout", type=int, default=300)
    args = parser.parse_args()
    if args.mode in ("scan", "demo") and (args.timeout <= 0 or args.test_timeout <= 0):
        parser.error("Timeouts must be positive seconds")
    try:
        if args.mode == "scan":
            scope = json.loads(args.scope.read_text(encoding="utf-8")) if args.scope else None
            complete = scan(args.target, args.output, args.semgrep, args.rules, args.baseline, args.syntax_python,
                            scope=scope, timeout=args.timeout, ca_bundle=args.ca_bundle)
            if args.tests:
                target = args.target.resolve()
                regression = run_tests(args.tests, target if target.is_dir() else target.parent, args.output,
                                       timeout=args.test_timeout)
                complete = complete and regression["status"] == "passed"
            page = build_report(args.output, args.baseline)
        elif args.mode == "report":
            page = build_report(args.run, args.baseline, args.output)
            record = load_record(args.run)
            complete = record["manifest"]["scan_status"] == "completed" and (record["regression"] or {}).get("status", "passed") == "passed"
        else:
            output = args.output.resolve()
            if output == SKILL or SKILL in output.parents:
                raise ValueError("Keep demo output outside the skill directory")
            output.mkdir(parents=True, exist_ok=False)
            for version in ("before", "after"):
                target = output / "examples" / version
                target.mkdir(parents=True)
                shutil.copyfile(SKILL / f"assets/examples/{version}.py.txt", target / "app.py")
            test = output / "examples/verify_fixed.py"
            shutil.copyfile(SKILL / "assets/examples/verify_fixed.py.txt", test)
            before = scan(output / "examples/before", output / "before", args.semgrep, SKILL / "assets/security-rules.yml", syntax_python=args.python, purpose="demo", timeout=args.timeout, ca_bundle=args.ca_bundle)
            after = scan(output / "examples/after", output / "after", args.semgrep, SKILL / "assets/security-rules.yml", output / "before", args.python, "demo", timeout=args.timeout, ca_bundle=args.ca_bundle)
            regression = run_tests([args.python, str(test)], test.parent, output / "after", timeout=args.test_timeout)
            page = build_report(output / "after", output / "before", demo=True)
            records = [load_record(output / value) for value in ("before", "after")]
            complete = before and after and [r["summary"]["finding_count"] for r in records] == [3, 0] and regression["status"] == "passed" and regression["executed_count"] == 7
        record = json.loads((page.parent / "assets/data.json").read_text(encoding="utf-8"))
        print(json.dumps({"status": "completed" if complete else "incomplete",
                          "acceptance_status": record["current"]["acceptance"]["status"],
                          "findings": record["current"]["summary"]["finding_count"],
                          "html": str(page), "zip": str(page.parent.parent / "report.zip")}, ensure_ascii=False))
        return 0 if complete else 2
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    sys.exit(main())
