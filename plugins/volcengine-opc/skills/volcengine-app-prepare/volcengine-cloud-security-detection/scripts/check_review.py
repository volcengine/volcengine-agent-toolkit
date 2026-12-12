#!/usr/bin/env python3
"""Generate a complete pending review and check bounded source acceptance."""
import argparse
import json
from pathlib import Path
import sys

from evidence import inventory, object_hash, regression_valid, sha256, source_path
from report import compare, identity, load_record, run_fingerprint, validator_fingerprint

CHECKS = {
    "scope": "语言、框架、规则适用范围及排除项逐一核对",
    "flows": "不可信输入到 SQL、命令、反序列化等危险操作的补查",
    "access": "本次源码中的认证、授权与信任边界",
    "secrets_outputs": "凭据、日志及输出隔离（沿用已批准的凭据例外）",
    "dependencies_config": "适用的依赖、构建和部署配置安全检查",
}


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def finding_plan(current, before):
    rows = []
    for origin, record in [("current", current)] + ([("before", before)] if before else []):
        for index, finding in enumerate(record["summary"]["findings"]):
            rows.append({"id": f"{origin}:{index}:{object_hash(finding)[:16]}", "origin": origin,
                         "rule_id": finding["rule_id"], "file": finding["file"],
                         "start_line": finding["start_line"], "end_line": finding["end_line"]})
    return rows


def init_review(run, baseline=None):
    run = Path(run).resolve(strict=True)
    current = load_record(run)
    before = load_record(baseline) if baseline else None
    output = run / "review.json"
    if output.exists():
        raise ValueError("review.json exists; do not overwrite prior review")
    review = {
        "schema_version": 1, "scan_fingerprint": run_fingerprint(run, False),
        "baseline": str(Path(baseline).resolve()) if baseline else None,
        "baseline_fingerprint": run_fingerprint(baseline, False) if baseline else None,
        "reviewer": "", "authority_ref": "",
        "checks": [{"id": key, "title": title, "status": "pending", "reason": "", "evidence": []}
                   for key, title in CHECKS.items()],
        "findings": [{**row, "status": "pending", "source": "", "sink": "", "analysis": "",
                      "reason": "", "evidence": []} for row in finding_plan(current, before)],
        "behavior": {"status": "pending", "reason": "", "evidence": [],
                     "positive_tests": [], "negative_tests": [], "removal_authorization_ref": ""},
    }
    write(output, review)
    return output


def referenced_evidence(rows, run, current):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Missing evidence references")
    files = (current["manifest"].get("coverage") or {}).get("files") or {}
    for ref in rows:
        if not isinstance(ref, dict) or ref.get("kind") not in ("source", "artifact"):
            raise ValueError("Evidence requires kind=source|artifact")
        if ref["kind"] == "source":
            relative = ref.get("path")
            if relative not in files:
                raise ValueError("Source reference is outside the current inventory")
            path = source_path(Path(current["manifest"]["source_root"]), relative)
            first, last = ref.get("start_line"), ref.get("end_line")
            if not isinstance(first, int) or not isinstance(last, int) or not 0 < first <= last <= len(path.read_bytes().splitlines()):
                raise ValueError("Source reference requires valid line range")
            expected = files[relative]
        else:
            path = source_path(run, ref.get("path"))
            if path.name in ("review.json", "gate.json") or not path.is_file():
                raise ValueError("Review cannot cite itself or a missing artifact")
            expected = sha256(path)
        if ref.get("sha256") != expected or sha256(path) != expected:
            raise ValueError("Evidence reference hash mismatch")


def check(run, baseline=None):
    run = Path(run).resolve(strict=True)
    reasons, uncovered = [], []
    result = {"schema_version": 1, "status": "review_required", "reasons": reasons,
              "uncovered": uncovered, "scope": "仅绑定本轮源码范围；不证明不存在漏洞"}
    try:
        current = load_record(run)
        manifest = current["manifest"]
        if manifest.get("schema_version") != 2 or manifest.get("purpose") != "project":
            raise ValueError("Historical/demo records cannot establish current project acceptance")
        if manifest.get("scan_status") != "completed":
            uncovered.extend(manifest.get("errors") or [])
            uncovered.extend(manifest.get("skipped") or [])
            raise ValueError("Scan incomplete; inspect execution and coverage evidence")
        coverage = manifest["coverage"]
        actual = inventory(Path(manifest["target"]), coverage["scope"])
        if actual != {k: v for k, v in coverage.items() if k != "missing"}:
            raise ValueError("Current source inventory differs from scan; rescan required")
        before = load_record(baseline) if baseline else None
        if before and not compare(before, current)["comparable"]:
            raise ValueError("Baseline project, target, configuration or scope differs")
        review_path = run / "review.json"
        if not review_path.exists():
            raise ValueError("Missing review.json; run init and review every required item")
        review = json.loads(review_path.read_text(encoding="utf-8"))
        if not isinstance(review, dict):
            raise ValueError("Review must be a JSON object")
        if (review.get("schema_version") != 1 or review.get("scan_fingerprint") != run_fingerprint(run, False)
                or review.get("baseline") != (str(Path(baseline).resolve()) if baseline else None)
                or review.get("baseline_fingerprint") != (run_fingerprint(baseline, False) if baseline else None)):
            raise ValueError("Review is stale or bound to a different scan/baseline")
        if not all(isinstance(review.get(k), str) and review[k].strip() for k in ("reviewer", "authority_ref")):
            reasons.append("Review requires attributable reviewer and authority reference")
        checks = review.get("checks")
        if not isinstance(checks, list) or not all(isinstance(r, dict) for r in checks) or sorted(r.get("id", "") for r in checks) != sorted(CHECKS):
            raise ValueError("Required review checks were deleted, duplicated or replaced")
        for row in checks:
            try:
                if row.get("status") not in ("verified", "not_applicable") or not isinstance(row.get("reason"), str) or not row["reason"].strip():
                    raise ValueError("pending/failed or missing reason")
                if row["id"] == "scope" and row["status"] != "verified":
                    raise ValueError("scope review is always required")
                referenced_evidence(row.get("evidence"), run, current)
            except (OSError, ValueError) as error:
                reasons.append(f"{row['id']}: {error}")
                uncovered.append({"check": row["id"], "status": row.get("status"), "reason": str(error)})
        expected = finding_plan(current, before)
        rows = review.get("findings")
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows) or sorted(r.get("id", "") for r in rows) != sorted(r["id"] for r in expected):
            raise ValueError("Original findings were deleted, duplicated or replaced")
        for row, original in zip(sorted(rows, key=lambda r: r["id"]), sorted(expected, key=lambda r: r["id"])):
            try:
                if any(row.get(k) != v for k, v in original.items()):
                    raise ValueError("Original finding identity was changed")
                if row.get("status") not in ("false_positive", "fixed"):
                    raise ValueError("Finding remains pending/confirmed")
                if row["status"] == "fixed":
                    if row["origin"] != "before":
                        raise ValueError("Current hit cannot be closed as fixed without a new scan")
                    finding = before["summary"]["findings"][int(row["id"].split(":")[1])]
                    if any(identity(finding) == identity(item) for item in current["summary"]["findings"]):
                        raise ValueError("Baseline finding still matches")
                if not all(isinstance(row.get(k), str) and row[k].strip() for k in ("source", "sink", "analysis", "reason")):
                    raise ValueError("Missing source, sink, path analysis or disposition reason")
                referenced_evidence(row.get("evidence"), run, current)
            except (OSError, ValueError) as error:
                reasons.append(f"{row['id']}: {error}")
        # Meaningful business regression is mandatory for any repair comparison.
        behavior = review.get("behavior") or {}
        if before:
            tests = current.get("regression")
            if not regression_valid(tests):
                reasons.append("Repair requires nonzero executed regression with verifiable runner results")
            else:
                if tests.get("source_inventory") != actual:
                    reasons.append("Regression source version differs from scan")
                test_hashes = tests.get("test_source_sha256")
                if not isinstance(test_hashes, dict) or not test_hashes:
                    reasons.append("Regression test source hashes are missing")
                elif any(not Path(file).is_file() or sha256(file) != expected for file, expected in test_hashes.items()):
                    reasons.append("Regression tests changed after execution; rerun required")
                try:
                    if behavior.get("status") != "verified" or not behavior.get("reason", "").strip():
                        raise ValueError("Behavior review is pending")
                    referenced_evidence(behavior.get("evidence"), run, current)
                    for group in ("positive_tests", "negative_tests"):
                        names = behavior.get(group)
                        if not isinstance(names, list) or not names:
                            raise ValueError(f"Missing {group}")
                        for name in names:
                            if not isinstance(name, str) or not name or not any(
                                    name in line and (line.rstrip().endswith("... ok") or " PASSED" in line)
                                    for line in tests["log"].splitlines()):
                                raise ValueError(f"Required test not verifiably passed: {name}")
                    removed = set((before["manifest"].get("coverage") or {}).get("files") or {}) - set(actual["files"])
                    if removed and not behavior.get("removal_authorization_ref", "").strip():
                        raise ValueError("Removed baseline files require authorized behavior change evidence")
                except (OSError, ValueError) as error:
                    reasons.append(str(error))
        if inventory(Path(manifest["target"]), coverage["scope"]) != actual:
            reasons.append("Current source changed while evaluating review; rescan required")
        result["status"] = "pass" if not reasons else "review_required"
        result["reviewed_checks"] = len(checks)
        result["reviewed_findings"] = len(rows)
        result["excluded"] = coverage.get("excluded", {})
        result["baseline_fingerprint"] = run_fingerprint(baseline, False) if baseline else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        reasons.append(str(error))
        result["status"] = "blocked"
    result["run_fingerprint"] = run_fingerprint(run)
    result["validator_sha256"] = validator_fingerprint()
    write(run / "gate.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("init", "gate"))
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "init":
            print(init_review(args.run, args.baseline))
            return 0
        result = check(args.run, args.baseline)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "pass" else 2
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    sys.exit(main())
