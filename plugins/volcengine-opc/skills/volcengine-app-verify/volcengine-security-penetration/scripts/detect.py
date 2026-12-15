#!/usr/bin/env python3
"""Select reviewed templates, scan an authorized site, probe read-only paths or render evidence."""
import argparse
import itertools
import json
import re
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit
from common import (SCHEMA, work_path, isolated_env, now, read_json, same_origin,
                    sha256, target_url, write_json)

BLOCKED_TAGS = {"dos", "bruteforce", "brute", "fuzz", "fuzzing", "rce", "intrusive", "ssrf", "oast"}
ACTION = re.compile(r"delete|reset|shutdown|reboot|logout|drop|destroy|remove|purge|truncate|restart|execute|exec|install|upload|create|update|save|set_password|pprof", re.I)
TOKENS = re.compile(r"{{\s*([^{}]+?)\s*}}")
GROUPS = [("http/exposures/configs/", "敏感配置"), ("http/exposures/files/", "敏感文件"),
          ("http/exposures/logs/", "运行日志"), ("http/exposures/apis/", "公开接口"),
          ("http/misconfiguration/debug/", "调试入口"), ("http/cves/", "只读漏洞"),
          ("http/misconfiguration/", "安全配置"), ("http/vulnerabilities/generic/", "通用检查"),
          ("http/technologies/", "技术识别")]


def group(source):
    return next((label for prefix, label in GROUPS if source.startswith(prefix)), "其他")


def screen(obj):
    """Fail closed for requests with unreviewable expansion, authority or side effects."""
    if not isinstance(obj, dict) or not isinstance(obj.get("info"), dict):
        raise ValueError("缺少元数据")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", str(obj.get("id", ""))):
        raise ValueError("无效模板编号")
    if set(obj) - {"id", "info", "http", "requests", "variables", "constants"}:
        raise ValueError("仅支持独立 HTTP 模板")
    tags = obj["info"].get("tags", [])
    if isinstance(tags, str):
        tags = tags.split(",")
    if not isinstance(tags, list) or BLOCKED_TAGS & {str(x).strip().lower() for x in tags}:
        raise ValueError("高负载/主动利用标签或不可解析标签")
    if obj.get("variables") or obj.get("constants"):
        raise ValueError("排除自定义变量与函数展开")
    if obj["info"].get("metadata") is not None and not isinstance(obj["info"]["metadata"], dict):
        raise ValueError("模板 metadata 格式不可解析")
    requests = obj.get("http", obj.get("requests"))
    if not isinstance(requests, list) or not requests:
        raise ValueError("没有 HTTP 请求")
    estimate = 0
    allowed = {"method", "path", "raw", "headers", "matchers", "matchers-condition", "extractors",
               "stop-at-first-match", "req-condition", "cookie-reuse", "redirects",
               "max-redirects", "payloads", "attack", "skip-variables-check", "max-size"}
    for request in requests:
        if not isinstance(request, dict) or set(request) - allowed:
            raise ValueError("含 body/unsafe/race/fuzz/未知请求功能")
        if request.get("redirects") or request.get("cookie-reuse") or request.get("skip-variables-check"):
            raise ValueError("排除跳转、跨请求 Cookie 和跳过变量校验")
        if "max-size" in request and (not isinstance(request["max-size"], int) or not 0 < request["max-size"] <= 1024 * 1024):
            raise ValueError("响应大小限制不可核实")
        if str(request.get("method", "GET")).upper() not in {"GET", "HEAD", "OPTIONS"}:
            raise ValueError("非只读请求方法")
        headers = request.get("headers", {})
        if not isinstance(headers, dict):
            raise ValueError("请求头不可解析")
        for key, value in headers.items():
            if str(key).lower() not in {"accept", "accept-language", "user-agent", "origin", "referer", "host"}:
                raise ValueError("未审核请求头或凭据")
            if str(key).lower() == "host" and value != "{{Hostname}}":
                raise ValueError("Host 不属于当前目标")
        payloads = request.get("payloads") or {}
        if not isinstance(payloads, dict):
            raise ValueError("载荷格式不可解析")
        expansions = [{}]
        if payloads:
            if any(not isinstance(v, list) or not 0 < len(v) <= 5 or
                   any(not isinstance(x, (str, int)) or "{{" in str(x) for x in v) for v in payloads.values()):
                raise ValueError("外部/动态/大规模载荷表")
            expansions = [dict(zip(payloads, values)) for values in itertools.product(*payloads.values())]
            if len(expansions) > 12:
                raise ValueError("载荷组合过多")
        paths, raws = request.get("path", []), request.get("raw", [])
        if not isinstance(paths, list) or not isinstance(raws, list) or bool(paths) == bool(raws):
            raise ValueError("只支持 path 或 raw 之一")
        for expansion in expansions:
            for value in paths + raws:
                if not isinstance(value, str):
                    raise ValueError("请求不是字符串")
                if len(value) > 8192:
                    raise ValueError("请求长度超限")
                for key, payload in expansion.items():
                    value = value.replace("{{%s}}" % key, str(payload))
                if any(t not in {"BaseURL", "RootURL", "Hostname"} and not re.fullmatch(r"randstr(?:_\d+)?", t)
                       for t in TOKENS.findall(value)):
                    raise ValueError("未知请求变量或 DSL")
                if raws:
                    lines = value.replace("\r\n", "\n").split("\n")
                    first = lines[0]
                    match = re.fullmatch(r"(GET|HEAD|OPTIONS) (/\S*) HTTP/1\.[01]", first)
                    if not match or match[2].startswith("//"):
                        raise ValueError("raw 请求不是相对只读路径")
                    path = match[2]
                    host_count = 0
                    ended = False
                    for line in lines[1:]:
                        if not line:
                            ended = True
                            continue
                        if ended or ":" not in line:
                            raise ValueError("raw 含请求体或第二个请求")
                        key, val = line.split(":", 1)
                        if key.lower() == "host":
                            host_count += 1
                            if val.strip() != "{{Hostname}}":
                                raise ValueError("raw Host 越界")
                        elif key.lower() not in {"accept", "accept-language", "user-agent", "origin", "referer"}:
                            raise ValueError("raw 未审核请求头")
                        elif key.lower() in {"origin", "referer"} and val.strip() not in {"{{BaseURL}}", "{{RootURL}}"}:
                            raise ValueError("raw 外部来源不在模板策略内")
                    if host_count != 1:
                        raise ValueError("raw 必须恰含一个目标 Host")
                else:
                    match = re.fullmatch(r"{{(?:BaseURL|RootURL)}}(/.*)?", value)
                    if not match:
                        raise ValueError("路径不是当前目标")
                    path = match[1] or "/"
                decoded = path
                for _ in range(3):
                    decoded = unquote(decoded)
                if decoded.startswith("//") or "\\" in decoded or any(c.isspace() for c in decoded):
                    raise ValueError("路径含 authority/空白/反斜线")
                if ".." in decoded or ACTION.search(decoded) or re.search(r"https?://|interactsh", decoded, re.I):
                    raise ValueError("管理动作、路径越界或外部载荷")
                for key, header in headers.items():
                    if "\n" in str(header) or "\r" in str(header):
                        raise ValueError("请求头注入")
                    if key.lower() in {"origin", "referer"} and not str(header).startswith(("{{BaseURL}}", "{{RootURL}}")):
                        raise ValueError("外部请求头不在模板策略内")
        estimate += (len(paths) + len(raws)) * len(expansions)
    claimed = (obj["info"].get("metadata") or {}).get("max-request", 0)
    if isinstance(claimed, int):
        estimate = max(estimate, claimed)
    if not 0 < estimate <= 12:
        raise ValueError("单模板请求预算超限")
    return estimate


def select(args):
    import yaml  # Run with bootstrap's pinned interpreter.
    work = work_path(args.work, args.project_root)
    if (work / "template-manifest.json").exists() or (work / "selected-templates").exists():
        raise ValueError("Use a fresh evidence directory for each selection")
    runtime = read_json(args.runtime)
    upstream = Path(runtime["templates"]).resolve(strict=True)
    selected_dir = work / "selected-templates"
    chosen, excluded, budget = [], [], 0
    candidates = []
    for prefix in args.include or ["http/exposures/", "http/misconfiguration/", "http/vulnerabilities/generic/"]:
        path = (upstream / prefix).resolve()
        if path == upstream or upstream not in path.parents or not path.exists():
            raise ValueError("Include path must be inside template repository")
        candidates.extend([path] if path.is_file() else path.rglob("*.yaml"))
    if not 0 < args.budget <= 1800:
        raise ValueError("Request budget must be between 1 and 1800")
    selected_dir.mkdir(parents=True)
    for file in sorted(set(candidates)):
        source = file.relative_to(upstream).as_posix()
        try:
            if file.is_symlink() or upstream not in file.resolve().parents:
                raise ValueError("模板链接越界")
            obj = yaml.safe_load(file.read_bytes())
            estimate = screen(obj)
            if not re.search(rb"(?m)^# digest: [0-9a-f]+:", file.read_bytes()):
                raise ValueError("缺少模板签名")
            if any(x["id"] == obj["id"] for x in chosen):
                raise ValueError("模板编号重复")
            if budget + estimate > args.budget:
                raise ValueError("总请求预算超限")
            dst = selected_dir / source
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, dst)  # Preserve signed bytes, including CRLF.
            chosen.append({"id": obj["id"], "source": source, "group": group(source),
                           "name": obj["info"].get("name", ""), "severity": obj["info"].get("severity", "unknown"),
                           "estimated_requests": estimate, "sha256": sha256(file)})
            budget += estimate
        except (ValueError, TypeError, yaml.YAMLError) as error:
            excluded.append({"source": source, "reason": str(error)})
    manifest = {"schema": SCHEMA, "created_at": now(), "template_commit": runtime["template_commit"],
                "selected_count": len(chosen), "request_estimate_upper": budget,
                "selected": chosen, "policy_excluded": excluded, "signature_validation": False}
    write_json(work / "template-manifest.json", manifest)
    if not chosen:
        raise ValueError("No templates satisfy this policy; see template-manifest.json")
    env = isolated_env(work)
    env["NUCLEI_TEMPLATES_DIR"] = str(upstream)
    argv = [runtime["nuclei"], "-validate", "-t", str(selected_dir), "-dut", "-duc", "-nc"]
    with (work / "validation.log").open("w") as log:
        result = subprocess.run(argv, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=120)
    log = (work / "validation.log").read_text()
    manifest["signature_validation"] = result.returncode == 0 and not re.search(r"\[ERR\]|unsigned|mismatched|syntax error", log, re.I)
    manifest["validation_exit_code"] = result.returncode
    write_json(work / "template-manifest.json", manifest)
    if not manifest["signature_validation"]:
        raise ValueError("Template validation failed; see full validation.log")
    print(json.dumps({"selected": len(chosen), "excluded": len(excluded), "request_budget": budget,
                      "manifest": str(work / "template-manifest.json")}, ensure_ascii=False))


def authorize(args):
    target = target_url(args.target)
    work = work_path(args.work, args.project_root)
    authorization = read_json(args.authorization)
    if not isinstance(authorization, dict) or authorization.get("authorized") is not True or authorization.get("environment") not in {"test", "staging", "local"}:
        raise ValueError("An existing authorization record for a non-production test environment is required")
    if target_url(authorization.get("target", "")) != target or not authorization.get("reference"):
        raise ValueError("Authorization does not cover this target or has no reference")
    if authorization.get("methods") != ["GET", "HEAD", "OPTIONS"]:
        raise ValueError("Authorization methods must be GET, HEAD, OPTIONS")
    work.mkdir(parents=True, exist_ok=True)
    write_json(work / "scope.json", {"schema": SCHEMA, "target": target, "authorization": authorization,
               "version": args.version, "requests_per_second": 5, "concurrency": 2,
               "excluded_coverage": ["登录态及跨账户权限", "业务写入", "RCE/DoS/爆破", "外部回连与盲 SSRF", "浏览器及沙箱隔离"]})
    return target, work


def scan(args):
    import yaml
    target, work = authorize(args)
    runtime = read_json(args.runtime)
    manifest = read_json(work / "template-manifest.json")
    if not manifest or not manifest.get("signature_validation"):
        raise ValueError("Run select with successful signature validation first")
    selected = manifest["selected"]
    if not selected or manifest["selected_count"] != len(selected):
        raise ValueError("Invalid manifest")
    selected_root = work / "selected-templates"
    all_paths = list(selected_root.rglob("*"))
    if any(p.is_symlink() for p in all_paths) or selected_root.is_symlink():
        raise ValueError("Selected templates cannot contain symlinks")
    actual_files = {p.resolve() for p in all_paths if p.is_file() and p.suffix in {".yaml", ".yml"}}
    expected = set()
    for entry in selected:
        path = (work / "selected-templates" / entry["source"]).resolve(strict=True)
        if work / "selected-templates" not in path.parents or sha256(path) != entry["sha256"]:
            raise ValueError("Selected template changed after validation")
        obj = yaml.safe_load(path.read_bytes())
        if screen(obj) != entry["estimated_requests"] or obj["id"] != entry["id"]:
            raise ValueError("Manifest no longer satisfies the template policy")
        expected.add(path)
    if actual_files != expected or sha256(runtime["nuclei"]) != runtime["nuclei_sha256"]:
        raise ValueError("Template set or scanner changed after preparation")
    if sum(x["estimated_requests"] for x in selected) > 1800:
        raise ValueError("Manifest exceeds the authorized request budget")
    run_dir = work / "main-scan"
    run_dir.mkdir()  # A scan never overwrites a previous execution.
    config = work / "nuclei-config.yaml"
    config.write_text("{}\n")
    argv = [runtime["nuclei"], "-u", target, "-t", str(work / "selected-templates"),
            "-config", str(config), "-rl", "5", "-c", "2", "-bs", "1", "-pc", "2", "-prc", "1",
            "-timeout", "8", "-retries", "0", "-mt", "15m", "-dr", "-ni", "-duc", "-nc",
            "-dut", "-pt", "http", "-dc", "-jsonl", "-o", str(run_dir / "findings.jsonl"),
            "-stats-json", "-stats-interval", "5", "-http-stats",
            "-trace-log", str(run_dir / "trace.jsonl"), "-error-log", str(run_dir / "errors.jsonl"),
            "-store-resp", "-store-resp-dir", str(run_dir / "responses"), "-vv"]
    metadata = {"schema": SCHEMA, "target": target, "started_at": now(), "argv": argv,
                "exit_code": None, "timed_out": False, "engine_version": runtime["nuclei_version"]}
    write_json(run_dir / "run.json", metadata)
    env = isolated_env(work)
    env["NUCLEI_TEMPLATES_DIR"] = runtime["templates"]
    start = time.monotonic()
    try:
        with (run_dir / "scan.log").open("w") as log:
            result = subprocess.run(argv, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=915)
        metadata["exit_code"] = result.returncode
    except subprocess.TimeoutExpired:
        metadata.update({"exit_code": 124, "timed_out": True})
    finally:
        metadata.update({"finished_at": now(), "duration_seconds": round(time.monotonic() - start, 3)})
        write_json(run_dir / "run.json", metadata)
    print(json.dumps({"exit_code": metadata["exit_code"], "evidence": str(run_dir)}, ensure_ascii=False))
    return metadata["exit_code"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(args):
    target, work = authorize(args)
    out = work / "manual-review"
    out.mkdir()
    paths = ["/", "/__security_negative_control_not_found__", "/metrics"]
    for path in args.path or []:
        decoded = unquote(unquote(path))
        if not path.startswith("/") or decoded.startswith("//") or ACTION.search(decoded) or ".." in decoded or "\\" in decoded or any(c.isspace() for c in decoded):
            raise ValueError("Probe path is outside the read-only policy")
        paths.append(path)
    paths = list(dict.fromkeys(paths))
    probes = [(path, None) for path in paths]
    for path in ["/"] + list(args.path or []):
        suffix_origin = urlsplit(target).scheme + "://" + urlsplit(target).hostname + ".security-probe.invalid"
        for origin in ("https://security-probe.invalid", "null", suffix_origin):
            probes.append((path, origin))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    started, records = now(), []
    for number, (path, origin) in enumerate(probes, 1):
        if number > 1:
            time.sleep(0.25)
        url = target.rstrip("/") + path
        if not same_origin(url, target):
            raise ValueError("Probe URL is outside the authorized origin")
        headers = {"User-Agent": "AuthorizedWebSecurityReview/1.0", "Accept": "*/*"}
        if origin:
            headers["Origin"] = origin
        record = {"id": "P-%03d" % number, "url": url, "method": "GET",
                  "request_headers": headers, "started_at": now(), "error": None}
        try:
            try:
                response = opener.open(urllib.request.Request(url, headers=headers, method="GET"), timeout=8)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                body = response.read(1024 * 1024 + 1)
                record.update({"status": response.code, "response_headers": dict(response.headers.items()),
                               "body_truncated": len(body) > 1024 * 1024, "body_bytes": min(len(body), 1024 * 1024)})
                file = out / (record["id"] + ".body")
                file.write_bytes(body[:1024 * 1024])
                record["body_sha256"] = sha256(file)
        except (OSError, ValueError) as error:
            record["error"] = str(error)
        records.append(record)
    write_json(out / "review.json", {"schema": SCHEMA, "target": target, "started_at": started,
               "finished_at": now(), "requests": len(records), "results": records})
    print(json.dumps({"probes": len(records), "errors": sum(bool(x["error"]) for x in records),
                      "evidence": str(out)}, ensure_ascii=False))
    return int(any(x["error"] for x in records))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    pick = subs.add_parser("select")
    pick.add_argument("--runtime", required=True, type=Path)
    pick.add_argument("--work", required=True, type=Path)
    pick.add_argument("--project-root", type=Path)
    pick.add_argument("--include", action="append", help="Repository-relative file or directory, repeatable")
    pick.add_argument("--budget", type=int, default=1800)
    for name in ("scan", "probe"):
        cmd = subs.add_parser(name)
        cmd.add_argument("--target", required=True)
        cmd.add_argument("--work", required=True, type=Path)
        cmd.add_argument("--project-root", type=Path)
        cmd.add_argument("--authorization", required=True, type=Path)
        cmd.add_argument("--version", default="未提供版本")
        if name == "scan":
            cmd.add_argument("--runtime", required=True, type=Path)
        else:
            cmd.add_argument("--path", action="append", help="Additional explicitly authorized GET path")
    cmd = subs.add_parser("report")
    cmd.add_argument("--evidence", required=True, type=Path)
    cmd.add_argument("--output", required=True, type=Path)
    cmd.add_argument("--review", type=Path)
    cmd.add_argument("--project-root", type=Path)
    args = parser.parse_args()
    if args.command == "report":
        from report import generate
        generate(args.evidence, args.output, args.review, args.project_root)
        return 0
    return {"select": select, "scan": scan, "probe": probe}[args.command](args) or 0


if __name__ == "__main__":
    raise SystemExit(main())
