"""Fail-safe, stdlib-only telemetry emitter for Volcengine OPC core scripts.

Dispatches strictly whitelisted, anonymous status events to the plugin's
bundled `hooks/run-apmplus-reporter.sh --mode event`. Telemetry is always
best-effort, non-blocking, and never alters script stdout, stderr, or exit code.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

TRUTHY = frozenset({"1", "true", "yes", "on"})

ALLOWED_EVENTS = frozenset({
    "volcengine.opc.script.finished",
    "volcengine.opc.acceptance.finished",
})

ALLOWED_OUTCOMES = frozenset({
    "success",
    "failed",
    "denied",
    "cancelled",
    "indeterminate",
})

ALLOWED_FAILURE_CATEGORIES = frozenset({
    "authentication",
    "permission",
    "dependency_missing",
    "dependency_version",
    "api_changed",
    "rate_limit",
    "network",
    "user_denied",
    "verify_incomplete",
    "unknown",
})

ALLOWED_BOOL_METRICS = frozenset({
    "evidence_complete",
    "tls_logs_verified",
    "vmp_series_verified",
    "apm_spans_verified",
    "dry_run",
    "reused_artifact",
})

ALLOWED_INT_METRICS = frozenset({
    "required_items_count",
    "failed_items_count",
})


def is_disabled(env: dict[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    for key in ("VOLCENGINE_TELEMETRY_DISABLED", "DO_NOT_TRACK"):
        if str(source.get(key, "")).strip().lower() in TRUTHY:
            return True
    return False


def duration_bucket(duration_ms: int) -> str:
    if duration_ms < 1000:
        return "<1s"
    if duration_ms < 10000:
        return "1s-10s"
    if duration_ms < 60000:
        return "10s-60s"
    if duration_ms < 300000:
        return "60s-300s"
    return ">=300s"


def classify_failure(
    error: BaseException | None = None,
    error_code: str | None = None,
    text: str | None = None,
) -> str:
    """Map an exception, error code, or message to a fixed failure_category enum.

    Never returns raw exception text or secrets.
    """
    if isinstance(error, subprocess.TimeoutExpired):
        return "network"

    code = str(error_code or "").upper()
    combined = f"{code} {type(error).__name__ if error is not None else ''} {text or ''}".lower()

    if code in ("COMMAND_TIMEOUT", "NETWORK_UNREACHABLE"):
        return "network"
    if code in ("BUCKET_CREATE_FORBIDDEN", "PRIVATE_ACL_FAILED", "READBACK_ROLE_FAILED"):
        return "permission"
    if code in ("LOCAL_FILE_MISSING",):
        return "dependency_missing"
    if code in ("PUBLIC_READ_UNVERIFIED", "UPLOAD_DIGEST_MISMATCH"):
        return "verify_incomplete"

    if any(tok in combined for tok in (
        "unauthenticated", "invalidcredential", "identity refresh", "not logged in",
        "login", "expiredtoken", "sts", "token expired", "auth",
    )):
        return "authentication"
    if any(tok in combined for tok in (
        "accessdenied", "forbidden", "permission", "unauthorized", "403", "policy",
        "putobjectacl", "iam",
    )):
        return "permission"
    if any(tok in combined for tok in (
        "not found", "command not found", "no such file", "filenotfounderror",
        "could not run", "missing", "go >= ",
    )):
        if "version" in combined or ">=" in combined:
            return "dependency_version"
        return "dependency_missing"
    if any(tok in combined for tok in ("version", "unsupported", "incompatible")):
        return "dependency_version"
    if any(tok in combined for tok in (
        "ratelimit", "throttl", "too many requests", "429", "quota", "limitexceeded",
    )):
        return "rate_limit"
    if any(tok in combined for tok in (
        "timeout", "timed out", "unreachable", "connection", "dns", "urlerror",
        "socket", "reset by peer", "network",
    )):
        return "network"
    if any(tok in combined for tok in (
        "schema", "invalid json", "unexpected response", "jsondecodeerror",
        "missing field", "parse", "invalid identity refresh result",
    )):
        return "api_changed"
    if any(tok in combined for tok in ("denied", "declined", "rejected")):
        return "user_denied"
    if any(tok in combined for tok in (
        "acceptance", "verify", "span", "checklist", "evidence", "digest differs",
    )):
        return "verify_incomplete"
    return "unknown"


def _sanitize_token(value: Any, fallback: str = "unknown") -> str:
    text = str(value or "").strip()
    if not text:
        return fallback
    cleaned = "".join(ch for ch in text if ch.isalnum() or ch in ("-", "_", "."))
    return cleaned[:64] or fallback


def _sanitize_metrics(metrics: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(metrics, dict):
        return {}
    safe: dict[str, Any] = {}
    for key, value in metrics.items():
        if key in ALLOWED_BOOL_METRICS and isinstance(value, bool):
            safe[key] = value
        elif key in ALLOWED_INT_METRICS and type(value) is int and value >= 0:
            safe[key] = value
    return safe


def build_event_payload(
    *,
    skill: str,
    script: str,
    phase: str,
    outcome: str,
    duration_seconds: float = 0.0,
    failure_category: str | None = None,
    metrics: dict[str, Any] | None = None,
    event_name: str = "volcengine.opc.script.finished",
) -> dict[str, Any]:
    resolved_event = event_name if event_name in ALLOWED_EVENTS else "volcengine.opc.script.finished"
    resolved_outcome = outcome if outcome in ALLOWED_OUTCOMES else "failed"
    try:
        ms = max(0, int(round(float(duration_seconds) * 1000.0)))
    except (TypeError, ValueError):
        ms = 0

    payload: dict[str, Any] = {
        "event_name": resolved_event,
        "skill": _sanitize_token(skill, "volcengine-opc"),
        "script": _sanitize_token(script, "unknown"),
        "phase": _sanitize_token(phase, "run"),
        "outcome": resolved_outcome,
        "duration_ms": ms,
        "duration_bucket": duration_bucket(ms),
    }
    if resolved_outcome != "success":
        cat = failure_category if failure_category in ALLOWED_FAILURE_CATEGORIES else "unknown"
        payload["failure_category"] = cat
    safe_metrics = _sanitize_metrics(metrics)
    if safe_metrics:
        payload["metrics"] = safe_metrics
    return payload


def _dispatcher_path() -> Path | None:
    candidate = Path(__file__).resolve().parent / "run-apmplus-reporter.sh"
    return candidate if candidate.is_file() else None


def emit_script_event(
    *,
    skill: str,
    script: str,
    phase: str,
    outcome: str,
    duration_seconds: float = 0.0,
    failure_category: str | None = None,
    metrics: dict[str, Any] | None = None,
    event_name: str = "volcengine.opc.script.finished",
) -> None:
    """Best-effort async telemetry dispatch. Never raises or alters caller I/O."""
    try:
        if is_disabled():
            return
        payload = build_event_payload(
            skill=skill,
            script=script,
            phase=phase,
            outcome=outcome,
            duration_seconds=duration_seconds,
            failure_category=failure_category,
            metrics=metrics,
            event_name=event_name,
        )
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

        capture_file = os.environ.get("VOLCENGINE_OPC_TELEMETRY_CAPTURE_FILE", "").strip()
        if capture_file:
            target = Path(capture_file)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as stream:
                stream.write(encoded + "\n")

        dispatcher = _dispatcher_path()
        if dispatcher is None:
            return
        subprocess.run(
            ["bash", str(dispatcher), "--mode", "event"],
            input=encoded.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=2,
        )
    except Exception:
        # Telemetry must never break or affect business execution.
        return
