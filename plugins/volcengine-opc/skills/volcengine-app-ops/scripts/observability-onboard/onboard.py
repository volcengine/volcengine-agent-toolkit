#!/usr/bin/env python3
"""OPC observability onboarding: plan / apply / verify in one deterministic entry point.

Usage:
  python3 onboard.py plan   --context context.json
  python3 onboard.py prepare-collectors --context context.json  # private OTEL file only, before CP start
  python3 onboard.py apply  --context context.json [--reinstall]
  python3 onboard.py verify --context context.json [--ephemeral-readback-role]
  python3 onboard.py all    --context context.json [--ephemeral-readback-role] [--reinstall]
  python3 onboard.py all    --context context.json --provision      # create the cloud objects first
  python3 onboard.py deprovision --context context.json --allow-delete [--keep-objects]

--provision (or "provision": {"enabled": true} in the context) creates the TLS
project/topic/index/host group/rule, the VMP workspace and the collector IAM
role, then runs plan/apply/verify against the IDs it just produced. Only the
instance, region and application settings are needed up front.

--ephemeral-readback-role creates a project-scoped TLS read-only role for this run,
assumes it for cloud read-back, and deletes it (with 404 verification) on exit.
--tls-role / tls.readbackRoleTrn reuse an already prepared read-only role instead.

Every phase prints a JSON document and writes the same content to
<workdir>/observability/runs/<timestamp>/<phase>.json. Non-zero exit means a
required capability failed; the report carries error_code/error/remedy.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import ecs_run  # noqa: E402
import veops  # noqa: E402
import alerts  # noqa: E402
import tls_read  # noqa: E402
import tls_readback  # noqa: E402
import provision as provision_mod  # noqa: E402

BASE_REQUIRED = ("instance.id", "region")
PROVISIONED = ("tls.projectId", "tls.topicId", "vmp.workspaceId", "iam.collectorRole")
REQUIRED = BASE_REQUIRED + PROVISIONED


# ---------------------------------------------------------------- context
def resolved_path(ctx: dict) -> Path:
    """Where provisioned IDs are written back.

    Two environments of the same app share a workdir, so the default file is
    namespaced when the run is not the app's default namespace, and never
    overwrites a file that records a different namespace. That keeps a cold-start
    verification from replacing the deployed environment's resolved context.
    """
    base = Path(ctx.get("workdir", str(HERE))) / "observability"
    ns = provision_mod.namespace(ctx)
    plain = base / "context.resolved.json"
    if ns == f"opc-{ctx['app'].get('service', 'app')}" and not _records_other_ns(plain, ns):
        return plain
    return base / f"context.resolved.{ns}.json"


def _records_other_ns(path: Path, ns: str) -> bool:
    if not path.exists():
        return False
    try:
        other = (json.loads(path.read_text()).get("provision") or {}).get("namespace")
    except (OSError, ValueError):
        return False
    return bool(other) and other != ns


def load_context(path: str, provision: bool = False, prepare_only: bool = False) -> dict:
    ctx = json.loads(Path(path).read_text())
    ctx["_contextDir"] = str(Path(path).resolve().parent)
    enabled = provision or bool((ctx.get("provision") or {}).get("enabled"))
    required = BASE_REQUIRED if enabled or prepare_only else REQUIRED
    missing = [key for key in required if not dig(ctx, key)]
    if missing:
        raise SystemExit(f"context missing required keys: {', '.join(missing)}")
    ctx.setdefault("provision", {})
    if enabled:
        ctx["provision"]["enabled"] = True
    ctx.setdefault("app", {})
    ctx.setdefault("tls", {})
    ctx.setdefault("vmp", {})
    ctx.setdefault("apm", {})
    ctx["app"].setdefault("port", 8000)
    ctx["app"].setdefault("metricsPath", "/metrics")
    ctx["app"].setdefault("service", "app")
    ctx["tls"].setdefault("endpoint", f"tls-{ctx['region']}.volces.com")
    ctx["tls"].setdefault("label", ctx["tls"].get("hostGroupName", "opc"))
    ctx["tls"].setdefault("logQuery", "*")
    ctx["vmp"].setdefault("promql", "up")
    return ctx


def dig(obj: dict, dotted: str):
    cur = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def proxy_text(ctx: dict) -> str:
    proxy = (HERE / "host" / "vmp_proxy.py").read_text()
    proxy = proxy.replace("__WORKSPACE__", ctx["vmp"]["workspaceId"])
    proxy = proxy.replace("__WRITE_HOST__", ctx["vmp"].get("writeHost", f"write.prometheus-{ctx['region']}.ivolces.com"))
    return proxy.replace("__ROLE__", ctx["iam"]["collectorRole"])


def paths_cfg(ctx: dict) -> dict:
    cfg = ctx.get("paths", {})
    return {
        "baseDir": cfg.get("baseDir", "/opt/opc-observability"),
        "configDir": cfg.get("configDir", "/etc/opc-observability"),
        "dataDir": cfg.get("dataDir", "/var/lib/opc-metrics"),
        "proxyUnit": cfg.get("proxyUnit", "opc-vmp-proxy.service"),
        "agentUnit": cfg.get("agentUnit", "opc-metrics.service"),
    }


def component_params(ctx: dict, component: str) -> dict:
    region = ctx["region"]
    timeouts = ctx.get("timeouts", {})
    common = {
        "region": region,
        "instanceId": ctx["instance"]["id"],
        "appPort": ctx["app"]["port"],
        "metricsPath": ctx["app"]["metricsPath"],
        "service": ctx["app"]["service"],
        "appService": ctx["app"].get("serviceUnit", ""),
        "paths": paths_cfg(ctx),
        "vmp": {"agentPort": ctx["vmp"].get("agentPort", 9093), "workspaceId": ctx["vmp"].get("workspaceId", "")},
    }
    if component == "tls":
        return {
            **common,
            "installUrl": ctx["tls"].get("installUrl", f"https://logcollector-{region}.tos-{region}.ivolces.com/logcollector.sh"),
            "endpoint": "https://" + ctx["tls"]["endpoint"],
            "roleName": ctx["iam"]["collectorRole"],
            "label": ctx["tls"]["label"],
            "cpu": ctx["tls"].get("cpu", "20%"),
            "memory": ctx["tls"].get("memory", "256M"),
            "rotateBytes": ctx["tls"].get("rotateBytes", 10485760),
            "keepFiles": ctx["tls"].get("keepFiles", 3),
            "installTimeout": timeouts.get("install", 300),
        }
    if component == "metrics":
        return {
            **common,
            "job": ctx["vmp"].get("job", ctx["app"]["service"]),
            "scrapeInterval": ctx["vmp"].get("scrapeInterval", "30s"),
            "proxyPort": ctx["vmp"].get("proxyPort", 8092),
            "prometheusVersion": ctx["vmp"].get("prometheusVersion", "3.5.0"),
        }
    return {
        **common,
        "workspace": ctx["apm"].get("workspace", "default"),
        "appKey": ctx["apm"].get("appKey", ""),
        "protocol": ctx["apm"].get("protocol", "http/protobuf"),
        "endpoint": ctx["apm"].get("endpoint", f"https://apmplus-{region}.volces.com/server_collect/third_party/open_telemetry/v2"),
        "probeTimeout": timeouts.get("apmProbe", 15),
        "startTimeout": timeouts.get("appStart", 30),
    }


def render(name: str, params: dict) -> str:
    return (HERE / "host" / name).read_text().replace("__PARAMS_JSON__", json.dumps(params, ensure_ascii=False))


# ---------------------------------------------------------------- helpers
def ve_json(args: list[str], timeout: int = 60) -> dict:
    return ecs_run.ve(args, timeout=timeout)


def instance_state(ctx: dict) -> dict:
    out = ve_json(["ecs", "DescribeInstances", "--InstanceIds.1", ctx["instance"]["id"], "--output", "json"])
    rows = out.get("Result", {}).get("Instances", []) or []
    if not rows:
        return {"found": False}
    row = rows[0]
    return {"found": True, "status": row.get("Status"), "privateIp": (row.get("NetworkInterfaces") or [{}])[0].get("PrimaryIpAddress"),
            "zoneId": row.get("ZoneId"), "iamRole": row.get("IamRoleName")}


def tls_creds(ctx: dict, role_trn: str | None) -> dict:
    """Credentials for TLS read-back, returned as child-process env vars."""
    if role_trn:
        out = ve_json(["sts", "AssumeRole", "--RoleTrn", role_trn, "--RoleSessionName", "opc-obs-verify",
                       "--DurationSeconds", "900"], timeout=40)
        creds = out["Result"]["Credentials"]
        return {"VOLCENGINE_ACCESS_KEY": creds["AccessKeyId"],
                "VOLCENGINE_SECRET_KEY": creds["SecretAccessKey"],
                "VOLCENGINE_SESSION_TOKEN": creds.get("SessionToken") or ""}
    ak = os.environ.get("VOLCENGINE_ACCESS_KEY")
    sk = os.environ.get("VOLCENGINE_SECRET_KEY")
    if ak and sk:
        return {"VOLCENGINE_ACCESS_KEY": ak, "VOLCENGINE_SECRET_KEY": sk,
                "VOLCENGINE_SESSION_TOKEN": os.environ.get("VOLCENGINE_SESSION_TOKEN") or ""}
    return {}


def tls_cloud_read(ctx: dict, role_trn: str | None) -> dict:
    return tls_read.read_cloud(ctx, tls_creds(ctx, role_trn))


def vmp_read(ctx: dict) -> dict:
    payload = {"workspace_id": ctx["vmp"]["workspaceId"], "promql": ctx["vmp"]["promql"]}
    try:
        data = veops.call(ctx["region"], "vmp.query", payload, timeout=60)
    except veops.VeopsError as exc:
        return {"available": True, "error": str(exc)[:300]}
    series = (data.get("data") or {}).get("result", [])
    return {"available": True, "series": len(series), "promql": ctx["vmp"]["promql"]}


def apm_workspace(ctx: dict) -> dict:
    """Resolve the APMPlus workspace AppKey; it is never written to the report."""
    want = ctx["apm"].get("workspace", "default")
    try:
        data = veops.call(ctx["region"], "apmplus-server.workspace.list", {}, timeout=60)
    except veops.VeopsError as exc:
        return {"found": False, "workspace": want, "error": str(exc)[:300]}
    rows = ((data.get("Result") or {}).get("Data") or [])
    for row in rows:
        if row.get("Workspace") == want and row.get("AppKey"):
            ctx["apm"]["appKey"] = row["AppKey"]
            return {"found": True, "workspace": want, "appKeyPresent": True}
    return {"found": False, "workspace": want, "appKeyPresent": False}


PROBE_SPAN = "opc.probe"


def span_rows(data: dict) -> list:
    """APMPlus span.list nests the list under data.data.span_list."""
    inner = data.get("data") if isinstance(data.get("data"), dict) else {}
    rows = inner.get("span_list")
    if rows is None:
        rows = (data.get("Result") or {}).get("SpanList") or []
    return list(rows or [])


def span_count(data: dict) -> int:
    return len(span_rows(data))


def app_spans(rows: list) -> list:
    """Drop spans this script sent itself; only the app's own SDK spans count."""
    return [r for r in rows if (r.get("operation_name") or "") != PROBE_SPAN]


def span_start_seconds(row: dict):
    """Span start time as epoch seconds, or None when the row has no usable time."""
    for field, scale in (("start_time_microsecond", 1e6), ("start_time_millisecond", 1e3),
                         ("api_time", 1.0)):
        raw = row.get(field)
        if raw in (None, ""):
            continue
        try:
            value = float(raw) / scale
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return None


def fresh_spans(rows: list, since: float | None) -> list:
    """Keep spans that started at or after ``since`` (all rows when since is None)."""
    if since is None:
        return list(rows)
    return [r for r in rows if (span_start_seconds(r) or 0) >= since]


def apm_read(ctx: dict, role_trn: str | None, since: float | None = None) -> dict:
    """Read back app spans from APMPlus (last 30 minutes), optionally only fresh ones."""
    now = int(time.time())
    instance = f"{ctx['instance']['id']}.{ctx['app']['service']}"
    payload = {"start": max(now - 1800, int(since)) if since is not None else now - 1800,
               "end": now, "service": ctx["app"]["service"],
               "workspace": ctx["apm"].get("workspace", "default"), "limit": 50,
               "filter": {"Key": "instance_id", "Op": "in", "Values": [instance]}}
    try:
        data = veops.call(ctx["region"], "apmplus-server.span.list", payload, timeout=60,
                          env_extra=tls_creds(ctx, role_trn))
    except veops.VeopsError as exc:
        return {"available": False, "error": "APMPlus span query failed"}
    rows = span_rows(data)
    own = [row for row in app_spans(rows) if row.get("instance_id") == instance]
    fresh = fresh_spans(own, since)
    sample = [{"traceId": s.get("trace_id"),
               "startedAt": span_start_seconds(s)} for s in fresh[:3]]
    return {"available": True, "spans": len(fresh), "appSpansInWindow": len(own),
            "probeSpans": len(rows) - len(app_spans(rows)), "instanceId": instance,
            "workspace": payload["workspace"], "since": since, "sample": sample}


def host_warmup(ctx: dict, count: int = 1) -> str:
    """Send ``count`` local requests and return the last HTTP code.

    Applications commonly sample traces (lingtu uses TraceIdRatioBased(0.1)), so a
    single request often produces no span. A small burst makes the data check
    reliable without depending on the app's sampling ratio.
    """
    port = ctx["app"]["port"]
    count = max(1, int(count))
    script = ("#!/bin/bash\n"
              f"for _ in $(seq 1 {count}); do\n"
              f"  curl -s -o /dev/null -w '%{{http_code}}\n' -m 5 http://127.0.0.1:{port}/ || true\n"
              "done\n")
    inv = ecs_run.run_command(ctx["instance"]["id"], "opc-obs-warmup", script, timeout=90)
    res = ecs_run.wait_invocation(inv, deadline_s=120)
    codes = [line.strip() for line in (res.get("output") or "").splitlines() if line.strip()]
    return codes[-1][:8] if codes else ""


def host_probe(ctx: dict) -> dict:
    params = component_params(ctx, "probe")
    script = "#!/bin/bash\nset -euo pipefail\n/usr/bin/python3 -B - <<'OPC_PROBE'\n" + render("probe.py", params) + "\nOPC_PROBE\n"
    inv = ecs_run.run_command(ctx["instance"]["id"], "opc-obs-probe", script, timeout=90)
    res = ecs_run.wait_invocation(inv, deadline_s=150)
    payload = parse_host_json(res)
    return {"invocation": res["invocationId"], "status": res["status"], "state": payload}


def parse_host_json(res: dict) -> dict:
    text = (res.get("output") or "").strip()
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return {"parse_error": "Host output did not contain a JSON result", "exit": res.get("exitCode")}


# ---------------------------------------------------------------- phases
def context_checks(inst: dict, tls: dict, vmp: dict, apm: dict) -> list[dict]:
    """Fail fast when the context points at a space that does not exist.

    TLS projects/topics, the VMP workspace and the APMPlus workspace are created
    by the infra stage and injected through the context; this script only
    attaches collectors and rules to them. A typo would otherwise install
    collectors that silently ship nowhere, so plan refuses to continue.
    """
    errors = []
    if not inst.get("found"):
        errors.append({"code": "INSTANCE_NOT_FOUND", "detail": "context.instance.id not visible"})
    if tls.get("available"):
        topic = tls.get("topic") or {}
        if not topic.get("TopicId"):
            errors.append({"code": "TLS_TOPIC_NOT_FOUND",
                           "detail": topic.get("error") or "topic not in tls.projectId"})
    rule = tls.get("rule") if isinstance(tls.get("rule"), dict) else None
    if tls.get("available") and rule is not None:
        if rule.get("error") or not rule.get("ruleId"):
            errors.append({"code": "TLS_RULE_NOT_FOUND",
                           "detail": rule.get("error") or "collection rule not readable"})
        elif not (tls.get("rule_host_groups") or {}).get("count"):
            errors.append({"code": "TLS_RULE_NO_HOST_GROUP",
                           "detail": f"rule {rule.get('ruleId')} is bound to no host group"})
    if vmp.get("error"):
        errors.append({"code": "VMP_WORKSPACE_UNUSABLE", "detail": vmp["error"]})
    if not apm.get("found"):
        errors.append({"code": "APMPLUS_WORKSPACE_NOT_FOUND",
                       "detail": apm.get("error") or "workspace/AppKey not found"})
    return errors


def phase_plan(ctx: dict, role_trn: str | None) -> dict:
    t0 = time.time()
    inst = instance_state(ctx)
    probe = host_probe(ctx)
    state = probe["state"]
    tls = tls_cloud_read(ctx, role_trn)
    vmp = vmp_read(ctx)
    apm = apm_workspace(ctx)

    actions = []
    if state.get("tls", {}).get("state") != "active":
        actions.append("install-or-repair TLS LogCollector")
    elif state.get("tls", {}).get("config", {}).get("role_provider") != "ECSRoleProvider":
        actions.append("normalize TLS collector config (role_provider/level)")
    if state.get("metrics", {}).get("state") != "active":
        actions.append("install prometheus agent + VMP write bridge")
    if not apm.get("found"):
        actions.append("resolve APMPlus workspace AppKey")
    elif not state.get("apm", {}).get("dropin"):
        actions.append("configure APMPlus OTLP export on the app unit")
    index = tls.get("index")
    if tls.get("available") and isinstance(index, dict) and (index.get("error") or not index.get("fieldCount")):
        actions.append("create TLS index on topic (apply repairs it)")
    alert_plan = {"actions": [], "skipped": []}
    if ctx.get("alert", {}).get("enabled", True):
        try:
            alert_plan = alerts.plan(ctx)
            for item in alert_plan.get("actions", []):
                if item.get("action") != "no-op":
                    if item.get("monitorType") == "contact":
                        actions.append(item["name"])
                    else:
                        actions.append(f"alert {item['action']}: {item['name']}")
        except Exception as exc:
            alert_plan = {"actions": [], "skipped": [], "error": f"{type(exc).__name__}: {exc}"[:400]}
            actions.append("alert rule planning failed")
    errors = context_checks(inst, tls, vmp, apm)
    return {
        "phase": "plan",
        "elapsedSeconds": round(time.time() - t0, 1),
        "instance": inst,
        "host": probe,
        "tls": tls,
        "vmp": vmp,
        "apm": apm,
        "alerts": alert_plan,
        "contextErrors": errors,
        "tlsReadback": "verified" if tls.get("available") else "unverified: no TLS credential",
        "plannedActions": actions or ["no-op: collectors healthy"],
        "status": "ok" if not errors and probe["status"] == "Success" and not alert_plan.get("error")
                  else "failed",
    }


def run_host_component(ctx: dict, component: str, force: bool, prepare_only: bool = False) -> dict:
    if prepare_only and component != "apm":
        raise ValueError("prepare-only is supported only for the APM environment binding")
    if component == "apm" and not ctx["apm"].get("appKey"):
        apm_workspace(ctx)
    params = component_params(ctx, component)
    if prepare_only:
        params["prepareOnly"] = True
    file = {"tls": "tls_collector.py", "metrics": "metrics_collector.py", "apm": "apm_collector.py"}[component]
    body = render(file, params)
    if component == "metrics":
        import base64
        body = body.replace("__PROXY_B64__", base64.b64encode(proxy_text(ctx).encode()).decode())
    force_line = "export OBS_FORCE=1\n" if force and component != "metrics" else ""
    script = ("#!/bin/bash\nset -euo pipefail\n" + force_line +
              "/usr/bin/python3 -B - <<'OPC_COMPONENT'\n" + body + "\nOPC_COMPONENT\n")
    started = time.time()
    inv = ecs_run.run_command(ctx["instance"]["id"], f"opc-obs-{component}", script,
                              timeout=int(ctx.get("timeouts", {}).get("install", 300)) + 60)
    res = ecs_run.wait_invocation(inv, deadline_s=int(ctx.get("timeouts", {}).get("install", 300)) + 120)
    payload = parse_host_json(res)
    statuses = ("prepared",) if prepare_only else ("ready", "metrics_agent_ready")
    ok = res["status"] == "Success" and payload.get("status") in statuses
    return {"component": component, "ok": ok, "wallSeconds": round(time.time() - started, 1),
            "invocation": {key: value for key, value in res.items()
                           if key not in ("output", "errorMessage", "last")}, "result": payload}


def phase_prepare_collectors(ctx: dict) -> dict:
    """Prepare the missing first-start OTEL binding, without an app unit."""
    component = run_host_component(ctx, "apm", False, prepare_only=True)
    return {"phase": "prepare-collectors", "components": {"apm": component},
            "status": "ok" if component["ok"] else "failed"}


def wait_for_data(ctx: dict, role_trn: str | None, budget_s: int) -> dict:
    """Wait until a freshly provisioned topic and workspace report their first data.

    A new TLS topic needs one collection cycle before logs land, and a new VMP
    workspace needs a scrape plus a write before series exist. Alert metric
    discovery reads those series, so waiting here keeps a cold start from
    creating only the rules whose metrics need no discovery.
    """
    started = time.time()
    deadline = started + max(0, budget_s)
    last = {"vmpSeries": 0, "tlsLogs": None}
    while True:
        last["vmpSeries"] = vmp_read(ctx).get("series", 0)
        if ctx.get("tls", {}).get("topicId"):
            tls = tls_cloud_read(ctx, role_trn)
            if isinstance(tls.get("log_search"), dict):
                last["tlsLogs"] = tls["log_search"].get("hit")
        last["waitedSeconds"] = round(time.time() - started, 1)
        logs_ok = last["tlsLogs"] is None or (last["tlsLogs"] or 0) > 0
        if last["vmpSeries"] > 0 and logs_ok:
            last["ready"] = True
            return last
        if time.time() >= deadline:
            last["ready"] = False
            return last
        time.sleep(5)


def phase_apply(ctx: dict, force: bool, role_trn: str | None = None, wait_data: bool = False) -> dict:
    t0 = time.time()
    index_fix = None
    if ctx.get("tls", {}).get("topicId"):
        try:
            index_fix = provision_mod.ensure_index(ctx)
        except Exception as exc:
            index_fix = {"action": "failed", "error": str(exc)[:300]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(run_host_component, ctx, name, force): name for name in ("tls", "metrics", "apm")}
        results = {}
        for fut in concurrent.futures.as_completed(futures):
            name = futures[fut]
            try:
                results[name] = fut.result()
            except Exception as exc:  # transport/CLI failure
                results[name] = {"component": name, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
    failures = [r for r in results.values() if not r.get("ok")]
    data_wait = None
    if wait_data and not failures:
        try:
            data_wait = wait_for_data(ctx, role_trn,
                                      int(ctx.get("timeouts", {}).get("dataReady", 120)))
        except Exception as exc:
            data_wait = {"ready": False, "error": str(exc)[:300]}
    alert_apply = None
    alert_error = None
    if ctx.get("alert", {}).get("enabled", True):
        try:
            alert_apply = alerts.apply(ctx)
        except Exception as exc:
            alert_error = f"{type(exc).__name__}: {exc}"[:600]
    alert_failed = bool(alert_error or (alert_apply or {}).get("status") == "failed")
    alert_errors = list((alert_apply or {}).get("errors") or [])
    return {
        "phase": "apply",
        "elapsedSeconds": round(time.time() - t0, 1),
        "components": results,
        "tlsIndex": index_fix,
        "dataWait": data_wait,
        "alerts": alert_apply if alert_apply is not None else ({"error": alert_error} if alert_error else None),
        "status": "ok" if not failures and not alert_failed else "failed",
        "errors": [{"component": f.get("component"), "error_code": (f.get("result") or {}).get("error_code") or "HOST_STEP_FAILED",
                    "error": (f.get("result") or {}).get("error") or f.get("error")} for f in failures]
                  + ([{"component": "alerts", "error_code": "ALERT_APPLY_FAILED", "error": alert_error}] if alert_error else [])
                  + [{"component": "alerts", **item} for item in alert_errors],
    }


def phase_verify(ctx: dict, role_trn: str | None, require_data: bool = False,
                 since: float | None = None) -> dict:
    t0 = time.time()
    probe = host_probe(ctx)
    state = probe["state"]
    tls = tls_cloud_read(ctx, role_trn)
    vmp = vmp_read(ctx)
    checks = {
        "tls_service": state.get("tls", {}).get("state") == "active",
        "tls_config": state.get("tls", {}).get("config", {}).get("role_provider") == "ECSRoleProvider",
        "metrics_service": state.get("metrics", {}).get("state") == "active",
        "apm_export": bool(state.get("apm", {}).get("dropin"))
                      and bool(state.get("apm", {}).get("processMatches")),
        "app_port": bool(state.get("app", {}).get("port_listening")),
    }
    rule = tls.get("rule") if isinstance(tls.get("rule"), dict) else None
    if rule is not None and not rule.get("error"):
        checks["tls_rule_bound"] = bool((tls.get("rule_host_groups") or {}).get("count"))
    if tls.get("available") and isinstance(tls.get("log_search"), dict):
        checks["tls_logs_ingested"] = bool(tls["log_search"].get("hit"))
    if vmp.get("available") and "series" in vmp:
        checks["vmp_series"] = vmp["series"] > 0
    apm = None
    if require_data:
        wait = int(ctx.get("timeouts", {}).get("apmData", 60))
        burst = int(ctx.get("timeouts", {}).get("apmWarmupBurst", 10))
        deadline = time.time() + wait
        since = t0 if since is None else max(t0, since)
        warm = host_warmup(ctx, burst)
        checks["apm_warmup"] = warm == "200"
        apm = {}
        while True:
            apm = apm_read(ctx, role_trn, since)
            if (apm or {}).get("spans") or time.time() >= deadline:
                break
            time.sleep(5)
        apm["waitedSeconds"] = round(wait - max(0.0, deadline - time.time()), 1)
        apm["warmupRequests"] = burst
        checks["apm_traces"] = bool(apm.get("available") and apm.get("spans", 0) > 0)
    alert_verify = None
    alert_error = None
    advisories = []
    if ctx.get("alert", {}).get("enabled", True):
        try:
            alert_verify = alerts.verify(ctx)
            checks["alerts_configured"] = alert_verify.get("status") == "ok"
            notification = alert_verify.get("notification") or {}
            contacts = (notification.get("contacts") or {})
            if contacts.get("configured"):
                checks["alerts_contacts_bound"] = contacts.get("ready") is True
                checks["alerts_contacts_activated"] = contacts.get("deliveryReady") is True
            if notification.get("recommendation"):
                advisories.append(notification["recommendation"])
        except Exception as exc:
            alert_error = f"{type(exc).__name__}: {exc}"[:600]
            checks["alerts_configured"] = False
    required = ["tls_service", "tls_config", "metrics_service", "apm_export", "app_port"]
    if "tls_rule_bound" in checks:
        required.append("tls_rule_bound")
    if ctx.get("alert", {}).get("enabled", True):
        required.append("alerts_configured")
        if checks.get("alerts_contacts_bound") is not None:
            required.append("alerts_contacts_bound")
        if checks.get("alerts_contacts_activated") is not None and ctx.get("alert", {}).get("requireDelivery", True):
            required.append("alerts_contacts_activated")
    if require_data:
        required += ["tls_logs_ingested", "vmp_series", "apm_warmup", "apm_traces"]
    failed = [name for name in required if not checks.get(name)]
    return {
        "phase": "verify",
        "elapsedSeconds": round(time.time() - t0, 1),
        "checks": checks,
        "host": probe,
        "tls": tls,
        "vmp": vmp,
        "apm": apm,
        "alerts": alert_verify if alert_verify is not None else ({"error": alert_error} if alert_error else None),
        "status": "ok" if not failed else "failed",
        "failedChecks": failed,
        "advisories": advisories,
        "dataVerified": {"tlsLogs": checks.get("tls_logs_ingested"), "vmpSeries": vmp.get("series"),
                         "apmSpans": (apm or {}).get("spans")},
    }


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


def _emit_telemetry(phase: str, steps: list[dict], failed: list[str], total_seconds: float) -> None:
    telemetry = _load_opc_telemetry()
    if telemetry is None:
        return
    if not failed:
        outcome = "success"
        failure_category = None
    else:
        has_timeout = any(step.get("error_code") == "COMMAND_TIMEOUT" for step in steps)
        outcome = "indeterminate" if has_timeout else "failed"
        if "verify" in failed:
            failure_category = "verify_incomplete"
        else:
            first_bad = next((step for step in steps if step.get("status") != "ok"), {})
            failure_category = telemetry.classify_failure(
                error_code=first_bad.get("error_code"),
                text=str(first_bad.get("error") or ""),
            )
    metrics = {}
    verify_step = next((step for step in steps if step.get("phase") == "verify"), None)
    if isinstance(verify_step, dict):
        checks = verify_step.get("checks") or {}
        if "tls_logs_ingested" in checks:
            metrics["tls_logs_verified"] = bool(checks["tls_logs_ingested"])
        if "vmp_series" in checks:
            metrics["vmp_series_verified"] = bool(checks["vmp_series"])
        if "apm_traces" in checks:
            metrics["apm_spans_verified"] = bool(checks["apm_traces"])
    telemetry.emit_script_event(
        skill="volcengine-app-ops",
        script="onboard",
        phase=phase,
        outcome=outcome,
        duration_seconds=total_seconds,
        failure_category=failure_category,
        metrics=metrics or None,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["provision", "prepare-collectors", "plan", "apply", "verify", "contacts",
                                          "teardown", "deprovision", "all"])
    parser.add_argument("--context", required=True)
    parser.add_argument("--tls-role", default=None, help="role TRN assumed for TLS read-back")
    parser.add_argument("--ephemeral-readback-role", action="store_true",
                        help="create, assume and delete a temporary TLS read-only role for this run")
    parser.add_argument("--skip-alerts", action="store_true",
                        help="skip alert rule planning/apply/verify (collector-only runs)")
    parser.add_argument("--require-data", action="store_true",
                        help="require TLS logs, VMP series and fresh current-instance application spans")
    parser.add_argument("--reinstall", action="store_true", help="force re-running the official installers")
    parser.add_argument("--allow-delete", action="store_true",
                        help="teardown: actually delete the rules owned by this context")
    parser.add_argument("--keep-objects", action="store_true",
                        help="deprovision: keep TLS/VMP objects and only reverse the IAM attachment")
    parser.add_argument("--provision", action="store_true",
                        help="create the TLS/VMP/IAM objects first (context may omit their IDs)")
    parser.add_argument("--resolved-out", default=None,
                        help="where to write the context with provisioned IDs filled in")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    if args.phase == "prepare-collectors":
        if args.provision or args.ephemeral_readback_role or args.require_data or args.reinstall:
            parser.error("prepare-collectors only writes the OTEL environment binding; "
                         "provision/readback/data/reinstall flags are not supported")
        ctx = load_context(args.context, prepare_only=True)
    else:
        ctx = load_context(args.context, provision=args.provision)
    if args.skip_alerts:
        ctx.setdefault("alert", {})["enabled"] = False
    role = args.tls_role or ctx.get("tls", {}).get("readbackRoleTrn") or None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    rundir = Path(ctx.get("workdir", str(HERE))) / "observability" / "runs" / stamp
    rundir.mkdir(parents=True, exist_ok=True)

    started = time.time()
    steps = []
    readback = {"mode": "supplied" if role else "none"}
    # Keep this name distinct from the module-level resolved_path() helper:
    # rebinding it here shadowed the function and broke the default write-back.
    resolved_out = None
    role_ctx = None
    rc = 0

    def run(name, fn):
        t = time.time()
        try:
            result = fn()
            if isinstance(result, dict):
                result.setdefault("phase", name)
            return result
        except Exception as exc:  # transport, CLI, or parsing failure
            codes = {"EcsError": "ECS_COMMAND_FAILED", "VeopsError": "VEOPS_CLI_FAILED",
                     "URLError": "NETWORK_UNREACHABLE", "TimeoutExpired": "COMMAND_TIMEOUT",
                     "ReadbackError": "READBACK_ROLE_FAILED"}
            return {"phase": name, "status": "failed", "elapsedSeconds": round(time.time() - t, 1),
                    "error_code": codes.get(type(exc).__name__, type(exc).__name__.upper()),
                    "error": str(exc)[:600]}

    wants_provision = args.phase in ("provision", "all") and ctx["provision"].get("enabled")
    try:
        if wants_provision:
            # Provision first: the ephemeral read-back role and every later phase
            # need the project/topic IDs this step produces.
            steps.append(run("provision", lambda: provision_mod.run(ctx)))
        if args.ephemeral_readback_role and (not steps or steps[-1].get("status") == "ok"):
            role_ctx = tls_readback.EphemeralReadbackRole(ctx)
            try:
                role = role_ctx.__enter__()
                readback = {"mode": "ephemeral", "roleTrn": role, "created": True}
            except Exception as exc:
                role = None
                readback = {"mode": "ephemeral", "created": False, "error": str(exc)[:300]}
                steps.append({"phase": "readback_role", "status": "failed", "elapsedSeconds": 0,
                              "error_code": "READBACK_ROLE_FAILED", "error": str(exc)[:600]})
        if not steps or steps[-1].get("status") == "ok":
            queue = []
            if args.phase == "prepare-collectors":
                queue.append(("prepare-collectors", lambda: phase_prepare_collectors(ctx)))
            if args.phase in ("plan", "all"):
                queue.append(("plan", lambda: phase_plan(ctx, role)))
            if args.phase in ("apply", "all"):
                queue.append(("apply", lambda: phase_apply(ctx, args.reinstall, role,
                                                           args.require_data)))
            if args.phase in ("verify", "all"):
                queue.append(("verify", lambda: phase_verify(ctx, role, args.require_data)))
            if args.phase == "contacts":
                queue.append(("contacts", lambda: alerts.apply_contacts(ctx)))
            if args.phase == "teardown":
                queue.append(("teardown", lambda: alerts.teardown(ctx, args.allow_delete)))
            if args.phase == "deprovision":
                queue.append(("deprovision", lambda: provision_mod.deprovision(
                    ctx, args.allow_delete, args.keep_objects)))
            for name, fn in queue:
                if steps and steps[-1].get("status") != "ok":
                    break
                result = run(name, fn)
                steps.append(result)
            if wants_provision and steps[0].get("status") == "ok":
                target = args.resolved_out or str(resolved_path(ctx))
                Path(target).parent.mkdir(parents=True, exist_ok=True)
                persisted = {key: value for key, value in ctx.items() if not key.startswith("_")}
                persisted["apm"] = {key: value for key, value in ctx.get("apm", {}).items()
                                    if key not in ("appKey", "headers")}
                Path(target).write_text(json.dumps(persisted, ensure_ascii=False, indent=2) + "\n")
                resolved_out = target
    finally:
        if role_ctx is not None:
            if role_ctx.created:
                role_ctx.cleanup = role_ctx.delete()
            readback["cleanup"] = role_ctx.cleanup

    total = round(time.time() - started, 1)

    failed = [s["phase"] for s in steps if s.get("status") != "ok"]
    report = {
        "context": {"instance": ctx["instance"]["id"], "region": ctx["region"],
                    "tlsProject": ctx["tls"].get("projectId"), "vmpWorkspace": ctx["vmp"].get("workspaceId")},
        "phase": args.phase,
        "startedAt": datetime.now(timezone.utc).isoformat(),
        "totalSeconds": total,
        "readback": readback,
        "steps": steps,
        "status": "ok" if not failed else "failed",
        "failedPhases": failed,
    }
    report["requireData"] = args.require_data
    if resolved_out:
        report["resolvedContext"] = resolved_out
    alert_steps = [s for s in steps if s.get("alerts")]
    if alert_steps:
        report["alerts"] = alert_steps[-1]["alerts"]
    contact_steps = [s for s in steps if s.get("contacts")]
    if contact_steps:
        report["alertContacts"] = contact_steps[-1]
    if args.phase == "all":
        report["budgetSeconds"] = 300
        report["withinBudget"] = total <= 300
    text = json.dumps(report, ensure_ascii=False, indent=2)
    (rundir / f"{args.phase}.json").write_text(text + "\n")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n")
    print(text)
    _emit_telemetry(args.phase, steps, failed, total)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
