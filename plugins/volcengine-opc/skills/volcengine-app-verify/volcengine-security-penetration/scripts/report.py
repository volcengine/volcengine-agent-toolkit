#!/usr/bin/env python3
"""Build an offline report from actual evidence without copying raw bodies or credentials."""
import argparse
from collections import Counter
import hashlib
import html
import json
import re
import shutil
import sys
import time
sys.dont_write_bytecode = True
import zipfile
from html_export import write_html_export
from pathlib import Path
from urllib.parse import urlsplit
from common import (ALIAS, SCHEMA, Publisher, work_path, jsonl, now, read_json,
                    same_origin, sha256, target_url, write_json)

CHECKS = [
    ("C-01", "敏感配置文件泄露", "http/exposures/configs/"),
    ("C-02", "敏感文件公开暴露", "http/exposures/files/"),
    ("C-03", "运行日志公开暴露", "http/exposures/logs/"),
    ("C-04", "调试入口公开暴露", "http/misconfiguration/debug/"),
    ("C-05", "已知漏洞只读检测", "http/cves/"),
]
LABELS = {"clear": "本轮未发现风险", "controlled": "当前访问受控", "valid": "符合检查条件",
          "finding": "发现匹配 · 查看结果", "failed": "执行失败",
          "evidence_insufficient": "证据不足", "inconclusive": "需要进一步复核",
          "not_run": "未执行", "execution_unknown": "执行状态待确认"}
EXECUTION_LABELS = {"completed": "执行记录完整", "failed": "执行失败",
                    "evidence_insufficient": "证据不足", "not_run": "未执行", "unknown": "执行状态待确认"}
GREEN = {"clear", "controlled", "valid"}
RISK_SECTIONS = [("description", "验证事实"), ("conditions", "触发条件"), ("impact", "潜在影响"),
                 ("severity_rationale", "评估依据"), ("limitations", "验证边界"),
                 ("recommendation", "整改建议"), ("verification", "复测验收")]
SEVERITY_LABELS = {"critical": "严重风险", "high": "高风险", "medium": "中风险",
                   "low": "低风险", "info": "信息项", "unknown": "级别待定"}


def integer(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def load(root):
    manifest = read_json(root / "template-manifest.json", {})
    run = read_json(root / "main-scan/run.json", {})
    scope = read_json(root / "scope.json", {})
    target = target_url(run.get("target") or scope.get("target", ""))
    issues, notices = [], []
    selected = manifest.get("selected", [])
    if not isinstance(selected, list):
        selected = []
    good = []
    for row in selected:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("id", "source", "sha256")):
            issues.append("模板清单存在格式错误")
            continue
        file = (root / "selected-templates" / row["source"]).resolve()
        if root not in file.parents or not file.is_file() or sha256(file) != row["sha256"]:
            issues.append("模板文件缺失或哈希不匹配")
        good.append(row)
    selected = good
    if len({x["id"] for x in selected}) != len(selected) or len(selected) != integer(manifest.get("selected_count")) or not selected:
        issues.append("模板数量或编号与清单不一致")
    events, bad_events = jsonl(root / "main-scan/findings.jsonl")
    trace, bad_trace = jsonl(root / "main-scan/trace.jsonl")
    errors, bad_errors = jsonl(root / "main-scan/errors.jsonl")
    issues.extend(bad_events + bad_trace + bad_errors)
    log_path = root / "main-scan/scan.log"
    log = log_path.read_text(errors="replace") if log_path.is_file() else ""
    stats = []
    for line in log.splitlines():
        if line.startswith("{"):
            try:
                row = json.loads(line)
                if isinstance(row, dict) and "percent" in row and "requests" in row:
                    stats.append(row)
            except ValueError:
                issues.append("运行统计存在无效 JSON")
    last = stats[-1] if stats else {}
    loaded = re.findall(r"Templates loaded for current scan:\s*(\d+)", log)
    signed = re.findall(r"Executing\s+(\d+)\s+signed templates", log)
    loaded_count = int(loaded[-1]) if loaded else 0
    signed_count = int(signed[-1]) if signed else 0
    startup_errors = [x for x in log.splitlines() if "[ERR]" in x or "[FTL]" in x]
    if startup_errors:
        issues.append("执行日志包含 %d 条错误（完整日志本地留存）" % len(startup_errors))
    trace_errors = [x for x in trace if x.get("error") not in {None, "", "none", "<nil>"}]
    if errors or trace_errors or integer(last.get("errors")):
        issues.append("扫描存在请求执行错误")
    if run.get("exit_code") != 0 or run.get("timed_out") or not run.get("finished_at"):
        issues.append("扫描未正常完成")
    if integer(last.get("percent")) != 100 or loaded_count != len(selected) or signed_count != len(selected):
        issues.append("最终进度、加载数量或有效签名数量不完整")
    seen = set()
    template_requests, template_errors = Counter(), Counter()
    for item in trace:
        in_scope = same_origin(item.get("input", ""), target)
        if not in_scope:
            issues.append("请求记录存在目标范围之外的入口")
        source = str(item.get("template", "")).replace("\\", "/")
        matches = [x for x in selected if source.endswith("/" + x["source"])]
        if len(matches) == 1 and in_scope:
            tid = matches[0]["id"]
            seen.add(tid)
            template_requests[tid] += 1
            if item.get("error") not in {None, "", "none", "<nil>"}:
                template_errors[tid] += 1
        else:
            issues.append("请求记录不能关联到所选模板")
    if len(seen) != len(selected):
        issues.append("部分所选模板没有可关联的请求记录")
    engine_requests = integer(last.get("requests"))
    if engine_requests != len(trace):
        notices.append("运行统计请求数 %d 与可核对记录 %d 相差 %d；不把差值补作已验证请求。" %
                       (engine_requests, len(trace), engine_requests - len(trace)))
        issues.append("请求统计与证据记录存在差异")
    by_template = {x["id"]: x for x in selected}
    public_events = []
    for n, event in enumerate(events, 1):
        tid = event.get("template-id")
        if tid not in by_template or not same_origin(event.get("matched-at", ""), target):
            issues.append("匹配记录不能关联到当前模板或目标")
            continue
        item = by_template[tid]
        public_events.append({"id": "E-%04d" % n, "template_id": tid, "name": item.get("name", tid),
                              "severity": item.get("severity", "unknown"),
                              "matcher": str(event.get("matcher-name", ""))[:100],
                              "group": item.get("group", "其他"), "status": "unreviewed"})
    probes = []
    probe_inventory_uncertain = False
    for file in sorted((root / "manual-review").glob("review*.json")):
        review = read_json(file, {})
        rows = review.get("results", [])
        if not isinstance(rows, list) or not same_origin(review.get("target", ""), target):
            notices.append("只读补查记录不完整或不属于当前目标")
            probe_inventory_uncertain = True
            continue
        complete = review.get("requests") == len(rows) and bool(review.get("finished_at"))
        if not complete:
            notices.append("只读补查元数据不完整；已有请求保留为证据不足")
            probe_inventory_uncertain = True
        for row in rows:
            if not isinstance(row, dict) or not same_origin(row.get("url", ""), target) or row.get("method") != "GET":
                notices.append("忽略无效或范围外补查记录")
                probe_inventory_uncertain = True
                continue
            headers = row.get("response_headers", {})
            request_headers = row.get("request_headers", {})
            row_complete = complete and isinstance(headers, dict) and isinstance(request_headers, dict)
            if not isinstance(headers, dict):
                headers = {}
            if not isinstance(request_headers, dict):
                request_headers = {}
                probe_inventory_uncertain = True
            headers = {str(k).lower(): str(v) for k, v in headers.items()}
            probes.append({"id": "P-%03d" % (len(probes) + 1), "source_id": row.get("id"),
                           "path": urlsplit(row["url"]).path, "origin_test": bool(request_headers.get("Origin")),
                           "origin": request_headers.get("Origin"), "status": integer(row.get("status")),
                           "error": bool(row.get("error")), "headers": headers, "evidence_complete": row_complete})
    # Count stored response statuses without publishing bodies.
    statuses = Counter()
    metrics_status = []
    response_count = 0
    for file in sorted((root / "main-scan/responses").rglob("*.txt")):
        text = file.read_text(errors="replace")
        codes = re.findall(r"(?m)^HTTP/\S+\s+(\d{3})\b", text)
        statuses.update(codes)
        response_count += len(codes)
        for match in re.finditer(r"Dumped HTTP response (https?://[^\s]+)\s+HTTP/\S+\s+(\d{3})", text):
            if same_origin(match[1], target) and urlsplit(match[1]).path == "/metrics":
                metrics_status.append(int(match[2]))
    if response_count != len(trace):
        notices.append("保存响应数量 %d 与请求记录 %d 不一致。" % (response_count, len(trace)))
        issues.append("部分请求缺少可核对响应")
    return {"manifest": manifest, "run": run, "scope": scope, "target": target, "selected": selected,
            "events": public_events, "probes": probes, "trace": trace, "loaded": loaded_count, "signed": signed_count,
            "engine_requests": engine_requests, "statuses": dict(statuses), "response_count": response_count,
            "template_requests": dict(template_requests), "template_errors": dict(template_errors),
            "probe_inventory_uncertain": probe_inventory_uncertain,
            "metrics_status": metrics_status, "issues": list(dict.fromkeys(issues)), "notices": notices,
            "startup_error_count": len(startup_errors), "request_error_count": max(len(errors), len(trace_errors), integer(last.get("errors")))}


def check_points(data):
    checks = []
    matched = {x["template_id"] for x in data["events"]}
    requests = data.get("template_requests", {})
    errors = data.get("template_errors", {})
    run = data["run"]
    main_started = bool(run.get("started_at") or data["loaded"] or data["trace"] or data["events"])
    manifest_reliable = bool(data["selected"]) and len(data["selected"]) == integer(data["manifest"].get("selected_count"))
    main_failed = bool(run.get("timed_out") or (run.get("exit_code") is not None and run["exit_code"] != 0))

    def add(item, execution, outcome, reason):
        item.update({"executed": execution in {"completed", "failed", "evidence_insufficient"},
                     "execution_status": execution, "execution_label": EXECUTION_LABELS[execution],
                     "status": outcome, "status_label": LABELS[outcome], "description": reason,
                     "evidence_file": "evidence/检测证据摘要.json"})
        checks.append(item)

    def probe_execution(rows):
        if not rows:
            return "unknown" if data.get("probe_inventory_uncertain") else "not_run"
        if any(x["error"] for x in rows):
            return "failed"
        if any(not x.get("evidence_complete", True) or not 100 <= x["status"] <= 599 for x in rows):
            return "evidence_insufficient"
        return "completed"

    def missing_status(execution):
        return "execution_unknown" if execution == "unknown" else execution

    for cid, title, prefix in CHECKS:
        selected = [x for x in data["selected"] if x["source"].startswith(prefix)]
        matches = [x for x in selected if x["id"] in matched]
        count = sum(requests.get(x["id"], 0) for x in selected)
        failures = sum(errors.get(x["id"], 0) for x in selected)
        if not selected:
            execution = "unknown" if main_started and not manifest_reliable else "not_run"
            reason = ("模板清单不完整，且缺少该方向的可关联请求；无法确认执行状态。" if execution == "unknown" else
                      "本轮未选取该方向的模板。")
        elif not count and not matches:
            execution = "unknown" if main_started else "not_run"
            reason = ("已选取模板，但没有可关联的请求或匹配记录；不能据此确认实际执行。" if main_started else
                      "已选取模板，尚无扫描启动或请求记录。")
        elif failures or main_failed:
            execution = "failed"
            reason = "该方向已有执行记录，但请求发生错误或扫描异常终止；已取得的匹配保留，不能据此判定检查通过。"
        elif data["issues"]:
            execution = "evidence_insufficient"
            reason = "已取得该方向的请求记录，但主扫描存在证据完整性缺口；零匹配不能作为已验证结论。"
        else:
            execution = "completed"
            reason = "所选路径与响应条件内没有对应规则匹配；不覆盖其他路径或主动利用。"
        outcome = "finding" if matches else ("clear" if execution == "completed" else missing_status(execution))
        if matches:
            reason = "对应模板产生匹配；结合风险与加固项的复核结论阅读，匹配本身不证明可利用性。" + (
                "" if execution == "completed" else "本项还存在%s，匹配记录与执行状态分别保留。" % EXECUTION_LABELS[execution])
        add({"id": cid, "title": title, "coverage": "%d 项所选模板 · %d 条请求记录" % (len(selected), count),
             "template_ids": [x["id"] for x in selected], "request_count": count, "request_error_count": failures},
            execution, outcome, reason)
    cors = [x for x in data["probes"] if x["origin_test"]]
    execution = probe_execution(cors)
    outcome = missing_status(execution)
    reason = "本轮没有可关联的 Origin 补查记录。"
    if execution == "failed":
        reason = "Origin 补查已有请求记录，但至少一条请求执行失败；未形成完整跨域策略结论。"
    elif execution == "evidence_insufficient":
        reason = "Origin 请求已记录，但响应状态或补查元数据不完整。"
    elif execution == "completed":
        if any(not 200 <= x["status"] < 300 for x in cors):
            execution, outcome = "evidence_insufficient", "evidence_insufficient"
            reason = "Origin 请求已执行，但存在非成功响应或重定向；尚不能评价最终资源的跨域读取策略。"
        elif any(x["headers"].get("access-control-allow-origin") or x["headers"].get("access-control-allow-credentials") for x in cors):
            outcome = "inconclusive"
            reason = "成功响应包含跨域许可字段，需要结合资源公开范围和凭据行为复核；不自动等同于漏洞。"
        else:
            outcome = "clear"
            reason = "所测入口的成功响应均未允许测试来源读取；未覆盖预检、其他 Origin 和登录态。"
    add({"id": "C-06", "title": "跨域读取策略", "coverage": "%d 条 Origin 请求记录" % len(cors),
         "probe_ids": [x["id"] for x in cors], "request_count": len(cors)},
        execution, outcome, reason)
    metrics = [x for x in data["probes"] if x["path"] == "/metrics" and not x["origin_test"]]
    codes = [x["status"] for x in metrics if not x["error"]]
    execution = probe_execution(metrics)
    if not metrics and data["metrics_status"]:
        codes = data["metrics_status"]
        execution = "evidence_insufficient" if data["issues"] else "completed"
    outcome = missing_status(execution)
    reason = "本轮没有可关联的匿名指标入口请求记录。"
    if execution == "failed":
        reason = "匿名指标入口请求已执行，但请求失败；不能将超时或连接错误判定为访问受控。"
    elif execution == "evidence_insufficient":
        reason = "已有匿名指标入口的请求或响应记录，但相关执行证据存在缺口；当前不作访问控制通过结论。"
    elif execution == "completed":
        controlled = bool(codes) and all(x in {401, 403} for x in codes)
        outcome = "controlled" if controlled else "inconclusive"
        reason = ("本次匿名请求被拒绝，未取得指标；只描述本轮入口与访问方式。" if controlled else
                  "请求已取得响应，但未满足 401/403 拒绝条件；404、跳转或返回页面不能直接证明访问控制生效。")
    add({"id": "C-07", "title": "监控指标访问控制", "coverage": "匿名入口 · %d 条请求或响应记录" % (len(metrics) or len(codes)),
         "probe_ids": [x["id"] for x in metrics], "request_count": len(metrics) or len(codes)},
        execution, outcome, reason)
    home = [x for x in data["probes"] if x["path"] == "/" and not x["origin_test"]]
    execution = probe_execution(home)
    outcome = missing_status(execution)
    reason = "本轮没有可关联的首页响应补查记录。"
    if execution == "failed":
        reason = "首页请求已执行，但请求失败；无法评价页面类型与字符编码。"
    elif execution == "evidence_insufficient":
        reason = "首页请求已有记录，但补查元数据或响应状态不完整。"
    elif execution == "completed":
        if any(not 200 <= x["status"] < 300 for x in home):
            execution, outcome = "evidence_insufficient", "evidence_insufficient"
            reason = "首页请求已有响应，但非成功响应不足以评价正常页面的类型与字符编码。"
        else:
            valid = all(re.search(r"^text/html\s*;.*charset\s*=\s*[\"']?utf-8\b", x["headers"].get("content-type", ""), re.I) for x in home)
            outcome = "valid" if valid else "inconclusive"
            reason = ("成功响应声明 HTML 与 UTF-8；该结果不包含 CSP、nosniff 或防嵌入头。" if valid else
                      "请求已执行，但响应未满足 HTML / UTF-8 检查条件；需结合实际资源类型复核适用性与配置。")
    add({"id": "C-08", "title": "页面类型与字符编码", "coverage": "%d 条首页请求记录" % len(home),
         "probe_ids": [x["id"] for x in home], "request_count": len(home)},
        execution, outcome, reason)
    return checks


def findings(data, review):
    grouped = {}
    for event in data["events"]:
        tid = event["template_id"]
        item = grouped.setdefault(tid, {"title": event["name"], "kind": "observation",
                    "severity": event["severity"],
                    "summary": "取得规则匹配线索，实际影响与可利用性仍需复核。",
                    "description": "本轮请求的响应满足所选模板的匹配条件，已保留对应事件记录；尚未完成针对该线索的独立验证。",
                    "conditions": "需确认实际组件、配置和访问条件与检测假设一致，并通过负对照排除通用错误页等误报。",
                    "impact": "现有证据不足以确定业务影响、受影响数据或攻击路径；风险应在独立复核后评估。",
                    "severity_rationale": "当前保留模板声明的级别作为复核线索，不将其视为本轮已确认漏洞的风险评级。",
                    "limitations": "未证明未授权访问、敏感数据泄露或可执行的攻击链；结论仅适用于本轮匹配记录。",
                    "recommendation": "对照原始响应、实际组件配置及不存在路径复核，确认问题后再制定整改措施。",
                    "verification": "复核记录应包含正向证据、负对照和实际影响；完成整改后使用相同条件重测。",
                    "event_ids": [], "probe_ids": []})
        item["event_ids"].append(event["id"])
        if tid == "http-missing-security-headers":
            item.update({"title": "浏览器安全响应头配置需加固", "kind": "hardening", "severity": "low",
                         "summary": "响应头匹配提示浏览器防护配置缺项，尚未证实可利用漏洞。",
                         "conditions": "需结合响应类型与页面用途评估。缺少 X-Frame-Options 时应同时核对 CSP 的 frame-ancestors；HSTS 应在有效 HTTPS 入口评估。",
                         "impact": "当应用另有内容注入、敏感页面可被外站嵌入或资源类型解释不一致等条件时，防护头缺失可能降低浏览器对脚本执行、页面嵌入和资源加载的限制能力。",
                         "severity_rationale": "按低风险配置加固项处理；响应头缺失本身不证明 XSS、点击劫持或传输降级，不按缺失头的数量叠加风险。",
                         "limitations": "未完成浏览器攻击验证、HTTPS 配置检查或全站路径覆盖；COOP、COEP、CORP 等策略需结合跨域资源与兼容性评估。",
                         "recommendation": "优先核对 CSP、frame-ancestors 与 nosniff；CSP 可先使用 Report-Only 验证资源兼容性。完成 HTTPS 部署与验证后再评估 HSTS，其余策略按业务需求配置。",
                         "verification": "在实际对外入口核对响应头及策略值，确认页面嵌入和资源加载行为符合预期；合法业务资源不受影响，不能仅以响应头存在判定防护有效。"})
    headers = grouped.get("http-missing-security-headers")
    if headers:
        missing = sorted({x["matcher"] for x in data["events"] if x["template_id"] == "http-missing-security-headers" and x["matcher"] not in {"", "None"}})
        headers["description"] = ("本轮响应头匹配记录提示缺少：" + "、".join(missing) + "。") if missing else "本轮响应满足安全响应头缺失模板的匹配条件；具体缺项需结合原始响应复核。"
    event_ids = {x["id"] for x in data["events"]}
    probe_ids = {x["id"] for x in data["probes"] if not x["error"] and x["status"]}
    reviewed = []
    used = set()
    for item in (review or {}).get("findings", []):
        if not isinstance(item, dict) or item.get("kind") not in {"confirmed", "hardening", "observation"}:
            raise ValueError("Invalid review finding")
        eids, pids = item.get("event_ids", []), item.get("probe_ids", [])
        if not isinstance(eids, list) or not isinstance(pids, list) or not (eids or pids) or not set(eids) <= event_ids or not set(pids) <= probe_ids:
            raise ValueError("Review references missing or failed evidence")
        if item.get("kind") == "confirmed" and not item.get("description"):
            raise ValueError("Confirmed findings require a review rationale")
        if used & set(eids):
            raise ValueError("Review reuses the same event in multiple findings")
        used.update(eids)
        keys = ("title", "summary", "description", "conditions", "impact", "severity_rationale",
                "limitations", "recommendation", "verification", "kind", "severity")
        if any(k in item and not isinstance(item[k], str) for k in keys):
            raise ValueError("Review descriptions must be text")
        reviewed.append({k: item.get(k, "") for k in keys} |
                        {"event_ids": eids, "probe_ids": pids})
    # Avoid counting reviewed template matches a second time.
    result = reviewed
    for item in grouped.values():
        item["event_ids"] = [x for x in item["event_ids"] if x not in used]
        if item["event_ids"]:
            result.append(item)
    for number, item in enumerate(result, 1):
        item["id"] = "F-%03d" % number
        item["label"] = {"confirmed": "已复核问题", "hardening": "加固建议", "observation": "观察 / 待复核"}[item["kind"]]
        item["severity_label"] = SEVERITY_LABELS.get(item["severity"], "级别待定")
        if item["kind"] == "observation":
            item["severity_label"] += " · 待核实" if item["severity"] == "info" else " · 模板级别，未确认"
        item["evidence_file"] = "evidence/检测证据摘要.json"
    return result


def esc(value):
    return html.escape(str(value), quote=True)


def render(summary, output, assets):
    checks_html = []
    for item in summary["checks"]:
        checks_html.append(
            '<details class="check-card" data-status="%s" data-execution="%s" data-executed="true"><summary><span class="check-symbol"></span>'
            '<span class="check-title">%s</span><span class="check-status">%s</span>'
            '<span class="check-subtitle">%s</span><span class="check-coverage">证据与范围 ↗</span></summary>'
            '<div class="check-detail"><p><strong>执行状态：</strong>%s</p><p>%s</p><a href="%s">查看脱敏证据</a></div></details>' %
            tuple(esc(x) for x in (item["status"], item["execution_status"], item["title"], item["status_label"], item["coverage"],
                                  item["execution_label"], item["description"], item["evidence_file"])))
    uncovered_html = "".join(
        '<div class="uncovered-item" data-status="%s"><div><strong>%s</strong><span class="uncovered-status">%s</span></div><p>%s</p><span>%s</span></div>' %
        tuple(esc(x) for x in (item["status"], item["title"], item["status_label"], item["description"], item["coverage"]))
        for item in summary["uncovered_checks"])
    finding_html = []
    for item in summary["findings"]:
        sections = '<dl class="risk-details">' + "".join(
            '<div class="risk-detail"><dt>%s</dt><dd>%s</dd></div>' % (esc(label), esc(item[key]))
            for key, label in RISK_SECTIONS if item.get(key)) + "</dl>"
        brief = item.get("summary") or item["description"]
        finding_html.append(
            '<details class="finding" data-kind="%s"><summary><span class="badge %s">%s</span>'
            '<div><strong>%s · %s</strong><div class="brief"><span class="risk-level">%s</span>%s</div></div></summary>'
            '<div class="finding-body">%s<pre class="evidence">%s</pre>'
            '<a href="%s">查看脱敏证据 →</a></div></details>' %
            (esc(item["kind"]), "info" if item["kind"] == "observation" else "warn", esc(item["label"]),
             esc(item["id"]), esc(item["title"]), esc(item["severity_label"]), esc(brief), sections,
             esc("记录编号：" + ", ".join(item["event_ids"] + item["probe_ids"])), esc(item["evidence_file"])))
    quality = [["模板清单 / 加载 / 签名", "%d / %d / %d" % (summary["selected_count"], summary["loaded_count"], summary["signed_count"])],
               ["可核对请求 / 保存响应", "%d / %d" % (summary["trace_count"], summary["response_count"])],
               ["运行统计请求数", summary["engine_request_count"]],
               ["运行退出码", summary["exit_code"]],
               ["运行日志错误 / 请求错误", "%d / %d" % (summary["startup_error_count"], summary["request_error_count"])],
               ["主扫描证据完整性", "存在缺口" if summary["issues"] else "所选范围可核对"],
               ["有执行记录的检查方向", summary["executed_check_count"]],
               ["已执行检查：失败 / 证据不足", "%d / %d" % (summary["failed_check_count"], summary["insufficient_check_count"])],
               ["未覆盖检查：未执行 / 状态待确认", "%d / %d" % (summary["not_run_check_count"], summary["unknown_check_count"])]]
    rows = lambda items: "".join("<tr>" + "".join("<td>" + esc(v) + "</td>" for v in row) + "</tr>" for row in items)
    markdown = ["# 火山引擎｜安全渗透测试报告", "", "检测对象：目标 A（地址已脱敏）",
                "", "检测版本：" + summary["version"], "", "检测时间：" + summary["started_at"], "",
                summary["verdict"], "", summary["boundary"], "", "## 检测结果（实际执行）", "",
                "| 检查点 | 执行状态 | 检查结果 | 范围 |", "|---|---|---|---|"]
    for item in summary["checks"]:
        markdown.append("| %s | %s | %s | %s |" % (item["title"], item["execution_label"], item["status_label"], item["coverage"]))
    if not summary["checks"]:
        markdown.extend(["", "本轮没有可确认的实际执行检查。"])
    for item in summary["checks"]:
        if item["execution_status"] != "completed" or item["status"] == "inconclusive":
            markdown.extend(["", "**" + item["title"] + "：** " + item["description"]])
    markdown.extend(["", "## 问题与复核", ""])
    for item in summary["findings"]:
        markdown.extend(["### " + item["id"] + " · " + item["title"], "", item["label"] + " · " + item["severity_label"], ""])
        if item.get("summary"):
            markdown.extend([item["summary"], ""])
        for key, label in RISK_SECTIONS:
            if item.get(key):
                markdown.extend(["**" + label + "：** " + item[key], ""])
        markdown.extend(["证据编号：" + ", ".join(item["event_ids"] + item["probe_ids"]), ""])
    markdown.extend(["## 未覆盖范围", "", "以下项目不计入已执行检查或绿色结果。", "",
                     "| 检查方向 | 状态 | 原因 |", "|---|---|---|"])
    for item in summary["uncovered_checks"]:
        markdown.append("| %s | %s | %s |" % (item["title"], item["status_label"], item["description"]))
    if not summary["uncovered_checks"]:
        markdown.extend(["", "预设检查方向均有执行记录；以下授权边界与排除范围仍未覆盖。"])
    markdown.extend([""] + ["- " + x for x in summary["excluded"]] + ["", "## 执行质量", "", "| 项目 | 结果 |", "|---|---|"])
    markdown.extend("| %s | %s |" % tuple(row) for row in quality)
    markdown.extend(["", "## 覆盖缺口与统计说明", ""])
    markdown.extend("- " + x for x in summary["issues"] + summary["notices"])
    markdown.extend(["", "## 脱敏证据", "", "[结构化证据摘要](evidence/检测证据摘要.json)",
                     "", "原始正文、请求头、模板内容和运行路径单独留存，不进入分享包。", ""])
    markdown.extend(["\\* 当前的扫描效果依赖于用户本地模型能力，不代表火山引擎真实安全能力的最新体现，为了获得更完整的安全使用体验，建议您登陆火山引擎的安全控制面进行进一步的配置和扫描。", ""])
    text = "\n".join(markdown)
    (output / "安全渗透测试报告.md").write_text(text, encoding="utf-8")
    data = dict(summary, reportMarkdown=text)
    replacements = {"DATE": esc(summary["started_at"][:10]), "VERDICT": esc(summary["verdict"]),
                    "STATE": "暂无可确认的执行结果" if not summary["checks"] else (
                        "部分结论待验证" if summary["pending_check_count"] or summary["issues"] else "实际执行结果已记录"),
                    "QUALITY_CLASS": "incomplete" if summary["issues"] or summary["pending_check_count"] else "complete",
                    "SELECTED": str(summary["selected_count"]), "LOADED": str(summary["loaded_count"]),
                    "RECORDS": str(summary["trace_count"] + summary["probe_count"]),
                    "GREEN": str(summary["green_count"]), "ATTENTION": str(summary["attention_count"]),
                    "EXECUTED": str(summary["executed_check_count"]),
                    "FAILED": str(summary["failed_check_count"]), "INSUFFICIENT": str(summary["insufficient_check_count"]),
                    "UNCOVERED": str(summary["uncovered_check_count"]), "NOT_RUN": str(summary["not_run_check_count"]),
                    "UNKNOWN": str(summary["unknown_check_count"]),
                    "EVENTS": str(summary["event_count"]), "VERSION": esc(summary["version"]),
                    "CHECK_CARDS": "\n".join(checks_html) or '<p class="empty-checks">本轮没有可确认的实际执行检查。请查看未覆盖范围与执行质量。</p>',
                    "UNCOVERED_ITEMS": uncovered_html or '<p class="scope-note">预设检查方向均有执行记录；以下授权边界与排除范围仍未覆盖。</p>',
                    "FINDING_CARDS": "\n".join(finding_html) or '<p class="scope-note">本轮没有规则匹配记录；请结合执行质量和覆盖范围阅读。</p>',
                    "QUALITY_ROWS": rows(quality), "NOTICES": "".join("<li>" + esc(x) + "</li>" for x in summary["issues"] + summary["notices"]) or "<li>本轮所选检测证据可核对。</li>",
                    "EXCLUDED": "".join("<li>" + esc(x) + "</li>" for x in summary["excluded"]),
                    "GENERATED": esc(summary["generated_at"]),
                    "REPORT_DATA": json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")}
    page = (assets / "index.html").read_text()
    for key, value in replacements.items():
        page = page.replace("@" + key + "@", value)
    if re.search(r"@[A-Z_]+@", page):
        raise ValueError("Unresolved report placeholder")
    (output / "index.html").write_text(page, encoding="utf-8")


def generate(evidence, output, review_path=None, project=None):
    root = work_path(evidence, project)
    output = work_path(output, project)
    if output == root or root in output.parents or output in root.parents:
        raise ValueError("Keep the shareable report separate from raw evidence")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty output directory")
    data = load(root)
    review = read_json(review_path) if review_path else None
    publish = Publisher(data["target"])
    if publish.text(output.name) != output.name:
        raise ValueError("Use a neutral output directory name without target addresses")
    result = findings(data, review)
    all_checks = check_points(data)
    checks = [x for x in all_checks if x["executed"]]
    uncovered = [x for x in all_checks if not x["executed"]]
    failed = sum(x["execution_status"] == "failed" for x in checks)
    insufficient = sum(x["execution_status"] == "evidence_insufficient" for x in checks)
    inconclusive = sum(x["status"] == "inconclusive" for x in checks)
    not_run = sum(x["execution_status"] == "not_run" for x in uncovered)
    unknown = len(uncovered) - not_run
    attention = sum(x["kind"] in {"confirmed", "hardening"} for x in result)
    green = sum(x["status"] in GREEN for x in checks)
    excluded = data["scope"].get("excluded_coverage") or ["登录态及跨账户权限", "业务写入", "RCE/DoS/爆破", "外部回连", "浏览器及沙箱隔离"]
    policy_excluded = data["manifest"].get("policy_excluded", [])
    excluded = list(excluded) + ["模板策略排除 %d 项；排除不等于测试通过。" % len(policy_excluded)]
    boundary = "绿色只描述对应检查条件；未覆盖登录态、业务写入及主动利用，不代表系统整体安全通过。"
    verdict = "本轮 %d 项检查有执行记录，%d 项绿色结果；%d 项执行失败、%d 项证据不足。" % (len(checks), green, failed, insufficient)
    if not checks:
        verdict = "本轮没有可确认的检查执行记录；未执行 %d 项，执行状态待确认 %d 项。" % (not_run, unknown)
    elif inconclusive:
        verdict += "%d 项结果需进一步复核。" % inconclusive
    summary = publish.clean({"schema": SCHEMA, "target": "已授权业务站点 · 目标 A（已脱敏）",
        "target_alias": ALIAS, "version": data["scope"].get("version", "未提供版本"),
        "generated_at": now(), "started_at": data["run"].get("started_at", "未提供时间"),
        "finished_at": data["run"].get("finished_at"), "duration_seconds": data["run"].get("duration_seconds"),
        "verdict": verdict,
        "boundary": boundary, "selected_count": len(data["selected"]), "loaded_count": data["loaded"],
        "signed_count": data["signed"], "trace_count": len(data["trace"]), "response_count": data["response_count"],
        "engine_request_count": data["engine_requests"], "probe_count": len(data["probes"]),
        "event_count": len(data["events"]), "attention_count": attention, "green_count": green,
        "executed_check_count": len(checks), "completed_check_count": len(checks) - failed - insufficient,
        "failed_check_count": failed, "insufficient_check_count": insufficient, "inconclusive_check_count": inconclusive,
        "pending_check_count": failed + insufficient + inconclusive, "uncovered_check_count": len(uncovered),
        "not_run_check_count": not_run, "unknown_check_count": unknown,
        "exit_code": data["run"].get("exit_code"), "startup_error_count": data["startup_error_count"],
        "request_error_count": data["request_error_count"], "issues": data["issues"], "notices": data["notices"],
        "excluded": excluded, "groups": dict(Counter(x.get("group", "其他") for x in data["selected"])),
        "statuses": data["statuses"], "checks": checks, "uncovered_checks": uncovered, "findings": result})
    # Only derived facts and safe header presence are published, never header values.
    public = publish.clean({"schema": SCHEMA, "events": data["events"],
        "probes": [{"id": x["id"], "status": x["status"], "error": x["error"], "origin_test": x["origin_test"],
                    "evidence_complete": x.get("evidence_complete", True),
                    "path_kind": "首页" if x["path"] == "/" else ("监控指标" if x["path"] == "/metrics" else "已授权只读入口"),
                    "html_utf8": bool(re.search(r"text/html.*charset\s*=\s*utf-8", x["headers"].get("content-type", ""), re.I)),
                    "acao_present": bool(x["headers"].get("access-control-allow-origin")),
                    "acac_present": bool(x["headers"].get("access-control-allow-credentials"))} for x in data["probes"]],
        "templates": [{"id": x["id"], "source": x["source"], "sha256": x["sha256"]} for x in data["selected"]],
        "check_execution": [{k: x.get(k) for k in ("id", "executed", "execution_status", "status",
                            "request_count", "template_ids", "probe_ids")} for x in all_checks],
        "quality": {"issues": data["issues"], "notices": data["notices"], "trace_count": len(data["trace"]),
                    "response_count": data["response_count"], "engine_request_count": data["engine_requests"]}})
    assets = Path(__file__).resolve().parents[1] / "assets"
    output.mkdir(parents=True, exist_ok=True)
    for directory in ("assets", "_shared"):
        shutil.copytree(assets / directory, output / directory)
    write_json(output / "evidence/检测证据摘要.json", public)
    write_json(output / "结果摘要.json", summary)
    render(summary, output, assets)
    # Address/secret scrub assertions cover every generated text file and filename.
    for file in output.rglob("*"):
        if file.is_file() and file.suffix in {".html", ".md", ".json"}:
            text = file.read_text(encoding="utf-8")
            if publish.text(text) != text:
                raise ValueError("Publication privacy check failed: " + file.name)
    checksums = {p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob("*")) if p.is_file()}
    write_json(output / "文件校验清单.json", checksums)
    html_export = write_html_export(output, "安全渗透测试报告.html")
    checksums[html_export.name] = sha256(html_export)
    write_json(output / "文件校验清单.json", checksums)
    archive = output.parent / (output.name + ".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for file in sorted(output.rglob("*")):
            if file.is_file():
                bundle.write(file, (Path("security-penetration-testing-report") / file.relative_to(output)).as_posix())
    print(json.dumps({"report": str(output / "index.html"), "archive": str(archive),
                      "green_checks": green, "attention": attention, "coverage_issues": len(data["issues"])}, ensure_ascii=False))
    return summary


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
                        skill="volcengine-security-penetration",
                        script="security_penetration",
                        phase="report",
                        outcome=outcome,
                        duration_seconds=duration_seconds,
                        failure_category=cat,
                    )
                return
    except Exception:
        return


def main():
    started = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--project-root", type=Path)
    args = parser.parse_args()
    try:
        generate(args.evidence, args.output, args.review, args.project_root)
        _emit_telemetry("success", time.perf_counter() - started)
    except Exception as exc:
        _emit_telemetry("failed", time.perf_counter() - started, error=exc)
        raise


if __name__ == "__main__":
    main()
