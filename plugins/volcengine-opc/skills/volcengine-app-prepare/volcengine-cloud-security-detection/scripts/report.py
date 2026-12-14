"""Build portable, data-driven visual reports from retained scan evidence."""
import argparse
from collections import Counter
import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import time
import zipfile
from html_export import write_html_export
from evidence import finding_keys, object_hash, sha256, source_path

SKILL = Path(__file__).resolve().parents[1]
FILES = {"manifest": "manifest.json", "summary": "summary.json", "sources": "sources.json",
         "raw": "raw.json", "sarif": "results.sarif", "regression": "regression.json"}


def load_record(path):
    path = Path(path).resolve(strict=True)
    record = {}
    for key, name in FILES.items():
        file = path / name
        if not file.exists() and key in ("regression", "raw", "sarif"):
            record[key] = None
            continue
        record[key] = json.loads(file.read_text(encoding="utf-8"))
    manifest, summary = record["manifest"], record["summary"]
    if (not isinstance(manifest, dict) or not isinstance(summary, dict)
            or any(record[key] is not None and not isinstance(record[key], dict) for key in ("raw", "sarif", "regression"))):
        raise ValueError("Evidence records must be JSON objects")
    if manifest.get("schema_version") not in (1, 2) or not isinstance(summary.get("findings"), list) or not isinstance(record["sources"], dict):
        raise ValueError(f"Unsupported evidence schema: {path}")
    if summary.get("finding_count") != len(summary["findings"]) or summary.get("scan_status") != manifest.get("scan_status"):
        raise ValueError(f"Inconsistent evidence: {path}")
    if not all(isinstance(item, dict) for item in summary["findings"]):
        raise ValueError("Finding records must be objects")
    if manifest.get("scan_status") == "completed":
        sarif = record["sarif"] or {}
        raw = record["raw"] or {}
        count = sum(len(run.get("results") or []) for run in sarif.get("runs") or [])
        if (not record["raw"] or not record["sarif"] or not sarif.get("runs") or not (raw.get("paths") or {}).get("scanned")
                or raw.get("errors") or (raw.get("paths") or {}).get("skipped") or raw.get("skipped_rules") or manifest.get("exit_code") != 0 or not manifest.get("scanned_paths") or manifest.get("errors")
                or manifest.get("skipped") or count != summary["finding_count"]
                or len(raw.get("results") or []) != count):
            raise ValueError(f"Completed status conflicts with evidence: {path}")
        finding_keys(record)
        root = Path(manifest["source_root"]).resolve()
        normalize = lambda values: {source_path(root, p).relative_to(root).as_posix() for p in values}
        if normalize(raw["paths"]["scanned"]) != normalize(manifest["scanned_paths"]):
            raise ValueError("Manifest and raw scanned paths differ")
        if manifest.get("schema_version") == 2:
            coverage = manifest.get("coverage") or {}
            if (not coverage.get("files") or coverage.get("errors") or coverage.get("missing")
                    or set(coverage["files"]) - normalize(manifest["scanned_paths"])
                    or coverage.get("scope_sha256") != object_hash(coverage.get("scope"))):
                raise ValueError("Completed status conflicts with independent source inventory")
            required = {"raw.json", "results.sarif", "summary.json", "sources.json", "rules.yml"}
            if not required.issubset(manifest.get("evidence_sha256") or {}):
                raise ValueError("Missing artifact integrity records")
            for filename, expected in manifest["evidence_sha256"].items():
                if Path(filename).name != filename or sha256(path / filename) != expected:
                    raise ValueError(f"Artifact hash mismatch: {filename}")
            if sha256(path / "rules.yml") != manifest["rules_sha256"]:
                raise ValueError("Rules snapshot hash mismatch")
            if set(manifest.get("source_sha256") or {}) != normalize(manifest["scanned_paths"]):
                raise ValueError("Scanned source hashes are incomplete")
            for file, expected in coverage["files"].items():
                if manifest["source_sha256"].get(file) != expected:
                    raise ValueError(f"Scan and inventory hashes differ: {file}")
            for file, source in record["sources"].items():
                if not isinstance(source, str) or hashlib.sha256(source.encode()).hexdigest() != manifest["source_sha256"].get(file):
                    raise ValueError(f"Source snapshot hash mismatch: {file}")
        for item in summary["findings"]:
            source = record["sources"].get(item["file"], "")
            snippet = "\n".join(source.splitlines()[item["start_line"] - 1:item["end_line"]])
            if not source or snippet != item["evidence"]:
                raise ValueError("Finding snippet differs from source snapshot")
    record["id"] = path.name
    record["label"] = Path(manifest["target"]).name
    record["acceptance"] = {"status": "review_required", "reasons": ["尚未完成强制复核与当前源码验收"],
                            "uncovered": []}
    if manifest.get("scan_status") != "completed":
        record["acceptance"]["status"] = "incomplete"
        record["acceptance"]["uncovered"] = manifest.get("errors", []) + manifest.get("skipped", [])
    gate = path / "gate.json"
    if gate.exists():
        saved = json.loads(gate.read_text(encoding="utf-8"))
        if saved.get("run_fingerprint") == run_fingerprint(path) and saved.get("validator_sha256") == validator_fingerprint():
            record["acceptance"] = saved
    return record


def run_fingerprint(path, include_review=True):
    path = Path(path)
    return object_hash({f.name: sha256(f) for f in sorted(path.iterdir())
                        if f.is_file() and f.name in set(FILES.values()) |
                        ({"rules.yml", "regression.log", "review.json"} if include_review else {"rules.yml", "regression.log"})})


def validator_fingerprint():
    scripts = Path(__file__).resolve().parent
    return object_hash({name: sha256(scripts / name) for name in ("check_review.py", "evidence.py", "report.py")})


def identity(item):
    return (item["rule_id"], item["file"], item.get("function", ""), re.sub(r"\s+", " ", item["evidence"]).strip())


def compare(before, current):
    if before is None:
        return None
    same_scope = all(before["manifest"].get(k) == current["manifest"].get(k)
                     for k in ("target", "source_root", "engine_version", "rules_sha256"))
    same_scope = same_scope and (before["manifest"].get("coverage") or {}).get("scope_sha256") == (current["manifest"].get("coverage") or {}).get("scope_sha256")
    demo_pair = all(r["manifest"].get("purpose") == "demo" for r in (before, current))
    # Prebuilt demo targets intentionally differ; never usable for project acceptance.
    if demo_pair:
        same_scope = before["manifest"]["rules_sha256"] == current["manifest"]["rules_sha256"]
    comparable = all(r["manifest"]["scan_status"] == "completed" for r in (before, current)) and same_scope
    result = {"comparable": comparable, "reason": "" if comparable else "检测不完整或项目、范围、引擎、规则不同，不能作修复通过结论。",
              "demo_only": demo_pair,
              "resolved": [], "persistent": [], "new": []}
    if not comparable:
        return result
    remaining = Counter(identity(item) for item in current["summary"]["findings"])
    for item in before["summary"]["findings"]:
        key = identity(item)
        status = "persistent" if remaining[key] else "resolved"
        if remaining[key]:
            remaining[key] -= 1
        result[status].append(item)
    for item in current["summary"]["findings"]:
        key = identity(item)
        if remaining[key]:
            result["new"].append(item)
            remaining[key] -= 1
    return result


def build_report(run, baseline=None, output=None, demo=False):
    run = Path(run).resolve(strict=True)
    current = load_record(run)
    before = load_record(baseline) if baseline else None
    destination = Path(output).resolve() if output else run
    if output:
        for source in [run] + ([Path(baseline).resolve()] if baseline else []):
            if destination == source or source in destination.parents or destination in source.parents:
                raise ValueError("Regenerated report output must be separate from input evidence")
        destination.mkdir(parents=True, exist_ok=False)
    page = destination / "report"
    page.mkdir(exist_ok=False)
    template = SKILL / "assets"
    shutil.copyfile(template / "index.html", page / "index.html")
    for name in ("assets", "_shared"):
        shutil.copytree(template / name, page / name)
    for label, source in [("current", run)] + ([("before", Path(baseline).resolve())] if before else []):
        evidence = page / "evidence" / label
        evidence.mkdir(parents=True)
        for name in list(FILES.values()) + ["rules.yml", "stdout.log", "stderr.log", "version.log", "syntax.log", "regression.log", "review.json", "gate.json"]:
            file = source / name
            if file.is_file():
                shutil.copyfile(file, evidence / name)
    data = {"schema_version": 1, "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "demo": demo or any(r["manifest"].get("purpose") == "demo" for r in [current] + ([before] if before else [])),
            "current": current, "before": before, "comparison": compare(before, current)}
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    (page / "assets/data.json").write_text(serialized + "\n", encoding="utf-8")
    safe_js = serialized.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    (page / "assets/data.js").write_text("window.SCAN_DATA = " + safe_js + ";\n", encoding="utf-8")
    comparison = data["comparison"]
    lines = ["# 火山引擎线上安全智能检测", "", f"- 检测状态：{current['manifest']['scan_status']}",
             f"- 范围验收状态：{current['acceptance']['status']}（绑定保存时源码；当前版本须重新执行 gate）",
             f"- 风险命中：{current['summary']['finding_count']}", f"- 检测文件：{len(current['manifest']['scanned_paths'])}",
             f"- 检测耗时：{current['manifest']['elapsed_seconds']} 秒"]
    lines += ["", "## 待复核与未覆盖范围", *[f"- {reason}" for reason in current["acceptance"].get("reasons", [])]]
    for item in current["acceptance"].get("uncovered", []):
        lines.append("- " + json.dumps(item, ensure_ascii=False))
    excluded = (current["manifest"].get("coverage") or {}).get("excluded") or {}
    lines += [f"- 明确排除：{file}；{item['reason']}；授权引用：{item['authorization_ref']}" for file, item in excluded.items()]
    if comparison:
        lines.append(f"- 对比有效：{comparison['comparable']}；未再命中 {len(comparison['resolved'])}；仍有命中 {len(comparison['persistent'])}；新增 {len(comparison['new'])}")
    for item in current["summary"]["findings"]:
        lines += ["", f"## {item['rule_id']}", f"位置：{item['file']}:{item['start_line']}", item["message"],
                  "```", item["evidence"], "```"]
    lines += ["", "零命中表示本轮规则范围内未匹配，不能证明不存在漏洞。"]
    lines += ["", "\\* 当前的扫描效果依赖于用户本地模型能力，不代表火山引擎真实安全能力的最新体现，为了获得更完整的安全使用体验，建议您登陆火山引擎的安全控制面进行进一步的配置和扫描。"]
    (destination / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (page / "evidence/comparison.json").write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_html_export(page, "线上安全检测报告.html")
    with zipfile.ZipFile(destination / "report.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
        for file in sorted(page.rglob("*")):
            if file.is_file():
                bundle.write(file, file.relative_to(destination))
        bundle.write(destination / "report.md", "report.md")
    return page / "index.html"


def _emit_telemetry(outcome, duration_seconds, error=None):
    try:
        import importlib.util
        for parent in Path(__file__).resolve().parents[:6]:
            candidate = parent / "hooks" / "opc_telemetry.py"
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location("_volcengine_opc_telemetry", candidate)
                if spec and spec.loader:
                    telemetry = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(telemetry)
                    cat = None if outcome == "success" else telemetry.classify_failure(
                        error=error, text=str(error) if error is not None else "",
                    )
                    telemetry.emit_script_event(
                        skill="volcengine-cloud-security-detection",
                        script="security_detection",
                        phase="report",
                        outcome=outcome,
                        duration_seconds=duration_seconds,
                        failure_category=cat,
                    )
                return
    except Exception:
        return


if __name__ == "__main__":
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(build_report(args.run, args.baseline, args.output))
        _emit_telemetry("success", time.perf_counter() - started)
    except Exception as exc:
        _emit_telemetry("failed", time.perf_counter() - started, error=exc)
        raise
