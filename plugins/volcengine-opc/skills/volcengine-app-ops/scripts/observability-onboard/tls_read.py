"""TLS read-back through the configured veops-cli executable.

The CLI already implements the TLS OpenAPI surface (``tls.topic.list``,
``tls.index.get``, ``tls.search``), so this module only selects the reads
onboarding needs and maps the envelopes into the report shape. Signing,
transport and retries stay in the CLI.

Topic detail comes from ``tls.topic.list`` scoped to the project:
``tls.topic.get`` answers an empty list for topics outside the default
project, which a project-scoped read must not depend on. Topic detail already
carries ProjectId/ProjectName, so no separate project query is issued. Each read gets one short retry: the data-plane API occasionally answers
``UPSTREAM_TIMEOUT`` or an empty list right after a role is assumed, and a
single flake should not be reported as a missing resource.
"""
from __future__ import annotations

import time

import veops

RETRY_PAUSE_SECONDS = 1.0


def _match(rows: list | None, key: str, value: str) -> dict | None:
    for row in rows or []:
        if isinstance(row, dict) and row.get(key) == value:
            return row
    return None


def _index_summary(data: dict) -> dict:
    fields = [item for item in (data.get("KeyValue") or []) if isinstance(item, dict)]
    return {
        "fieldCount": len(fields),
        "fields": [item.get("Key") for item in fields][:20],
        "fullText": data.get("FullText"),
        "enableAutoIndex": data.get("EnableAutoIndex"),
    }


def _read_matched(region: str, action: str, payload: dict, creds: dict,
                  rows_key: str, id_key: str, id_value: str) -> dict:
    error = ""
    for attempt in range(2):
        try:
            row = _match(veops.call(region, action, payload, timeout=60, env_extra=creds).get(rows_key),
                         id_key, id_value)
        except veops.VeopsError as exc:
            error = str(exc)[:300]
        else:
            if row is not None:
                return row
            error = f"{id_value} not in {action}"
        if attempt == 0:
            time.sleep(RETRY_PAUSE_SECONDS)
    return {"error": error}


def _read_with_retry(region: str, action: str, payload: dict, creds: dict, pick, **kwargs) -> dict:
    error = ""
    for attempt in range(2):
        try:
            return pick(veops.call(region, action, payload, timeout=60, env_extra=creds, **kwargs))
        except veops.VeopsError as exc:
            error = str(exc)[:300]
            if attempt == 0:
                time.sleep(RETRY_PAUSE_SECONDS)
    return {"error": error}


def _rule_summary(data: dict) -> dict:
    """tls.rule.get nests the rule under RuleInfo; older shapes are flat."""
    info = data.get("RuleInfo") if isinstance(data.get("RuleInfo"), dict) else data
    return {"ruleId": info.get("RuleId"), "ruleName": info.get("RuleName"),
            "topicId": info.get("TopicId"), "pause": info.get("Pause"),
            "paths": info.get("Paths") or []}


def _bound_host_groups(data: dict) -> dict:
    rows = data.get("HostGroupInfos") or data.get("HostGroups") or []
    return {"count": len(rows), "ids": [r.get("HostGroupId") for r in rows if isinstance(r, dict)][:5]}


def read_cloud(ctx: dict, creds: dict | None) -> dict:
    """Read topic/index/recent logs; per-item errors stay in the report."""
    tls = ctx["tls"]
    if not creds:
        return {"available": False, "reason": "no TLS credential (pass --tls-role or VOLCENGINE_ACCESS_KEY)"}
    region = ctx["region"]
    out: dict = {"available": True, "transport": "veops-cli"}
    out["topic"] = _read_matched(region, "tls.topic.list",
                                 {"project_id": tls["projectId"], "page_size": 50}, creds,
                                 "Topics", "TopicId", tls["topicId"])
    out["index"] = _read_with_retry(region, "tls.index.get", {"topic_id": tls["topicId"]}, creds, _index_summary)

    if tls.get("ruleId"):
        out["rule"] = _read_with_retry(region, "tls.rule.get", {"rule_id": tls["ruleId"]},
                                       creds, _rule_summary)
        out["rule_host_groups"] = _read_with_retry(
            region, "tls.rule.bound-host-groups", {"rule_id": tls["ruleId"]}, creds,
            _bound_host_groups)

    minutes = int(tls.get("logWindowMinutes", 30))
    now = int(time.time())
    payload = {"topic_id": tls["topicId"], "query": tls.get("logQuery", "*"),
               "start": now - minutes * 60, "end": now,
               "limit": int(tls.get("logLimit", 5)), "sort": "desc"}

    def summarize(data: dict) -> dict:
        logs = data.get("Logs") or []
        return {"hit": data.get("HitCount"), "count": data.get("Count"), "windowMinutes": minutes,
                "sample": [str(log.get("__content__", ""))[:220] for log in logs[:2]]}

    out["log_search"] = _read_with_retry(region, "tls.search", payload, creds, summarize, no_save=True)
    return out
