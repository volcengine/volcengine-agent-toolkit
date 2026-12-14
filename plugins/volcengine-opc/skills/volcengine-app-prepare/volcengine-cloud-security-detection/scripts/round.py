#!/usr/bin/env python3
"""固定安全轮次编排：一次扫描 + 并行依赖审计 + 批量分诊，修复后一次复扫。

替代临场编排。首轮只跑一次全量扫描，命中按规则分组写入 triage.md；
修复后带 --baseline 复扫一次并自动生成待复核清单。扫描不完整直接失败，
不允许带着 skipped/errors 继续复核。

用法：
  python3 round.py scan \
    --target /abs/W/staging --output /abs/W/security/before \
    --rules /abs/W/rules.yml --semgrep /abs/security-env/bin/semgrep \
    [--pip-audit /abs/security-env/bin/pip-audit --requirements /abs/P/requirements.txt]

  python3 round.py rescan \
    --target /abs/W/staging --output /abs/W/security/after \
    --baseline /abs/W/security/before \
    --rules /abs/W/rules.yml --semgrep /abs/security-env/bin/semgrep \
    [--tests /abs/venv/bin/python -B -m unittest discover -s tests -v]

只用标准库；扫描、报告和门禁仍由 detect.py / check_review.py 完成。
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from runtime import run_process

HERE = Path(__file__).resolve().parent
DETECT = HERE / "detect.py"
CHECK_REVIEW = HERE / "check_review.py"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def requirements_digest(requirements):
    """Only a flat resolved lock can bind reuse without resolving other inputs."""
    content = Path(requirements).read_bytes()
    lines = [line.strip() for line in content.decode("utf-8").splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    if not lines or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9][A-Za-z0-9.!+_-]*", line)
                        for line in lines):
        raise SystemExit("Audit reuse requires a flat, fully pinned resolved lock")
    return hashlib.sha256(content).hexdigest()


def reuse_dependency_audit(run, requirements):
    previous = Path(run).resolve()
    audit = load_json(previous / "round.json").get("dependency_audit", {})
    report = previous / "dependency-audit.json"
    if (audit.get("status") != "completed" or audit.get("exit_code") not in (0, 1)
            or audit.get("requirements_sha256") != requirements_digest(requirements)
            or audit.get("report_sha256") != hashlib.sha256(report.read_bytes()).hexdigest()):
        raise SystemExit("Dependency audit is incomplete, unbound or changed; audit the current lock")
    return {**audit, "reused_from": str(previous)}


def start_dependency_audit(pip_audit, requirements, output, timeout=300, resolved=False):
    """依赖审计与 semgrep 并行；失败不阻塞扫描，但会记录在 round.json。"""
    if not pip_audit:
        return None
    if not requirements:
        raise SystemExit("--pip-audit 需要同时提供 --requirements")
    lock_sha = requirements_digest(requirements) if resolved else None
    staging = output.parent / (".audit-" + output.name)
    staging.mkdir(parents=True, exist_ok=False)
    report = staging / "dependency-audit.json"
    command = [pip_audit, "-r", str(requirements), "--format", "json", "--output", str(report)]

    def execute():
        start = time.monotonic()
        with (staging / "dependency-audit.err").open("w") as log:
            try:
                code = run_process(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=timeout).returncode
                log.write("Dependency audit exited with status %s; stderr withheld.\n" % code)
            except subprocess.TimeoutExpired:
                log.write("Dependency audit timed out; invocation process tree stopped.\n")
                code = 124
            except OSError:
                log.write("Dependency audit could not start.\n")
                code = 127
        return code, round(time.monotonic() - start, 3)

    executor = ThreadPoolExecutor(max_workers=1)
    return {"future": executor.submit(execute), "executor": executor,
            "staging": staging, "output": output, "requirements": requirements,
            "requirements_sha256": lock_sha}


def collect_dependency_audit(state):
    if not state:
        return {"status": "skipped"}
    try:
        code, elapsed = state["future"].result()
    finally:
        state["executor"].shutdown(wait=True)
    state["output"].mkdir(parents=True, exist_ok=True)
    for name in ("dependency-audit.json", "dependency-audit.err"):
        source = state["staging"] / name
        if source.exists():
            shutil.move(str(source), str(state["output"] / name))
    shutil.rmtree(str(state["staging"]), ignore_errors=True)
    report = state["output"] / "dependency-audit.json"
    result = {"status": "failed", "exit_code": code, "elapsed_seconds": elapsed}
    try:
        data = load_json(report)
        dependencies = data.get("dependencies")
        if (code in (0, 1) and isinstance(dependencies, list) and dependencies
                and all(isinstance(d, dict) and isinstance(d.get("vulns"), list)
                        and not d.get("skip_reason") for d in dependencies)):
            # pip-audit 命中漏洞时退出码为 1，报告仍有效，不能记为执行失败。
            vulns = [d for d in data["dependencies"] if d.get("vulns")]
            result["status"] = "completed"
            result["vulnerable_packages"] = len(vulns)
            result["vulnerabilities"] = sum(len(d.get("vulns", [])) for d in vulns)
            if state["requirements_sha256"]:
                if requirements_digest(state["requirements"]) != state["requirements_sha256"]:
                    result["status"] = "failed"
                else:
                    result["requirements_sha256"] = state["requirements_sha256"]
                    result["report_sha256"] = hashlib.sha256(report.read_bytes()).hexdigest()
    except (OSError, ValueError, AttributeError):
        result["vulnerabilities"] = None
    return result


def group_findings(findings):
    groups = {}
    for finding in findings:
        rule = finding.get("rule_id", "unknown")
        entry = groups.setdefault(rule, {
            "title": (finding.get("metadata") or {}).get("title", rule),
            "severity": finding.get("severity", ""),
            "count": 0,
            "locations": [],
        })
        entry["count"] += 1
        entry["locations"].append("%s:%s" % (finding.get("file", "?"), finding.get("start_line", "?")))
    return groups


def write_triage(output, manifest, summary, audit, phase):
    findings = summary.get("findings", [])
    groups = group_findings(findings)
    lines = [
        "# 安全分诊（%s）" % phase,
        "",
        "- 扫描状态：%s" % summary.get("scan_status"),
        "- 扫描文件：%s" % len(manifest.get("scanned_paths", [])),
        "- 规则数：%s" % manifest.get("rule_count"),
        "- 命中：%s（%s 条规则）" % (len(findings), len(groups)),
        "- 依赖审计：%s" % json.dumps(audit, ensure_ascii=False),
        "",
        "## 按规则分组",
        "",
        "| 规则 | 标题 | 级别 | 数量 |",
        "| --- | --- | --- | --- |",
    ]
    for rule, entry in sorted(groups.items(), key=lambda item: -item[1]["count"]):
        lines.append("| %s | %s | %s | %s |" % (rule, entry["title"], entry["severity"], entry["count"]))
    lines += ["", "## 待复核明细", "", "| # | 规则 | 位置 |", "| --- | --- | --- |"]
    for index, finding in enumerate(findings, 1):
        lines.append("| %s | %s | %s:%s |" % (
            index, finding.get("rule_id"), finding.get("file"), finding.get("start_line")))
    lines += [
        "",
        "## 复核提示",
        "",
        "- 同一规则同一模式的命中可以共用一次分析，但每条仍保留自己的行号与源码哈希证据。",
        "- 先把本轮全部命中修完，再执行一次 rescan；不要逐条复扫。",
        "- 真实风险标 confirmed 并修复；只有有证据的误报才能关闭。",
        "",
    ]
    path = output / "triage.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def run_scan(args, phase):
    output = Path(args.output).resolve()
    if output.exists():
        raise SystemExit("输出目录已存在，保留历史记录并换一个新目录：%s" % output)
    output.parent.mkdir(parents=True, exist_ok=True)
    audit = (reuse_dependency_audit(args.audit_run, args.requirements)
             if args.audit_run else None)
    audit_state = (None if audit else start_dependency_audit(
        args.pip_audit, args.requirements, output, args.audit_timeout, args.resolved_lock))
    command = [
        sys.executable, str(DETECT), "scan",
        "--target", str(Path(args.target).resolve()),
        "--output", str(output),
        "--rules", str(Path(args.rules).resolve()),
        "--semgrep", args.semgrep,
        "--timeout", str(args.timeout), "--test-timeout", str(args.test_timeout),
    ]
    if args.baseline:
        command += ["--baseline", str(Path(args.baseline).resolve())]
    if args.scope:
        command += ["--scope", str(Path(args.scope).resolve())]
    if args.tests:
        command += ["--tests"] + list(args.tests)
    try:
        result = subprocess.run(command)
    finally:
        collected = collect_dependency_audit(audit_state)
    if audit:
        try:
            shutil.copyfile(Path(args.audit_run) / "dependency-audit.json", output / "dependency-audit.json")
            unchanged = (
                requirements_digest(args.requirements) == audit["requirements_sha256"]
                and hashlib.sha256((output / "dependency-audit.json").read_bytes()).hexdigest()
                == audit["report_sha256"])
        except (OSError, ValueError, SystemExit):
            unchanged = False
        if not unchanged:
            audit = {**audit, "status": "failed"}
    else:
        audit = collected
    manifest = load_json(output / "manifest.json")
    summary = load_json(output / "summary.json")
    triage = write_triage(output, manifest, summary, audit, phase)
    complete = (result.returncode == 0 and summary.get("scan_status") == "completed"
                and audit.get("status") != "failed")
    record = {
        "phase": phase,
        "status": "completed" if complete else "incomplete",
        "scan_exit_code": result.returncode,
        "scanned_files": len(manifest.get("scanned_paths", [])),
        "rule_count": manifest.get("rule_count"),
        "findings": summary.get("finding_count"),
        "rules_hit": len(group_findings(summary.get("findings", []))),
        "dependency_audit": audit,
        "triage": str(triage),
        "next": ("修复本轮全部命中后执行一次 rescan"
                 if phase == "scan" else "填写 review.json 后执行 check_review.py gate"),
    }
    (output / "round.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False))
    if not complete:
        print("扫描或依赖审计不完整：先修规则覆盖、目标范围或审计证据，不要进入复核。", file=sys.stderr)
        return 2
    if phase == "rescan" and not args.no_init:
        init = [sys.executable, str(CHECK_REVIEW), "init", "--run", str(output)]
        if args.baseline:
            init += ["--baseline", str(Path(args.baseline).resolve())]
        subprocess.run(init, check=False)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="phase", required=True)
    for name in ("scan", "rescan", "audit"):
        sub = commands.add_parser(name)
        sub.add_argument("--output", required=True)
        sub.add_argument("--pip-audit", required=name == "audit")
        sub.add_argument("--requirements", required=name == "audit")
        sub.add_argument("--audit-timeout", type=int, default=300)
        sub.add_argument("--resolved-lock", action="store_true", help="Bind audit reuse to a flat resolved lock")
        if name == "audit":
            continue
        sub.add_argument("--target", required=True)
        sub.add_argument("--rules", required=True, help="项目规则 YAML，必须覆盖实际语言与文件类型")
        sub.add_argument("--scope", help="额外排除范围 JSON，包含 reason 和 authorization_ref")
        sub.add_argument("--semgrep", required=True)
        sub.add_argument("--baseline", help="rescan 必填：首轮扫描目录")
        sub.add_argument("--audit-run", help="Reuse a completed audit of the identical resolved lock")
        sub.add_argument("--timeout", type=int, default=300)
        sub.add_argument("--test-timeout", type=int, default=300)
        sub.add_argument("--tests", nargs=argparse.REMAINDER)
        sub.add_argument("--no-init", action="store_true", help="rescan 后不自动生成待复核清单")
    args = parser.parse_args()
    if args.audit_timeout <= 0:
        parser.error("--audit-timeout must be positive")
    if args.phase == "audit":
        output = Path(args.output).resolve()
        if output.exists():
            parser.error("--output already exists; preserve the previous run")
        audit = collect_dependency_audit(start_dependency_audit(
            args.pip_audit, args.requirements, output, args.audit_timeout, resolved=True))
        record = {"phase": "audit", "dependency_audit": audit}
        (output / "round.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        print(json.dumps(record))
        return 0 if audit["status"] == "completed" and audit.get("vulnerabilities") == 0 else 2
    if args.timeout <= 0 or args.test_timeout <= 0:
        parser.error("Scan and regression timeouts must be positive")
    if args.audit_run and (not args.requirements or args.pip_audit):
        parser.error("--audit-run needs --requirements and cannot also start --pip-audit")
    if args.phase == "rescan" and not args.baseline:
        parser.error("rescan 需要 --baseline 指向首轮结果")
    if not Path(args.rules).is_file():
        parser.error("--rules 不存在：%s" % args.rules)
    return run_scan(args, args.phase)


if __name__ == "__main__":
    sys.exit(main())
