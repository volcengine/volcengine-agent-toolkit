"""Single entry point for the configured veops-cli executable.

Alert rules, TLS read-back and metric queries all call the CLI through this
wrapper, so invocation, credential passing and envelope parsing exist once.
Temporary role credentials travel in the child environment, never in argv.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile


class VeopsError(RuntimeError):
    pass


def cli() -> str:
    return os.environ.get("VEOPS_CLI", "veops-cli")


def child_env(extra: dict | None = None) -> dict:
    env = os.environ.copy()
    env.setdefault("VEOPS_READ_ONLY", "false")
    if extra:
        env.update(extra)
    return env


def call(region: str | None, action: str, payload: dict | None = None, write: bool = False,
         timeout: int = 90, env_extra: dict | None = None, no_save: bool = False) -> dict:
    """Run one action and return the envelope's ``data`` object."""
    cmd = [cli()]
    if region:
        cmd += ["--region", region]
    cmd += [action, "--format", "json"]
    if no_save:
        cmd.append("--no-save")
    tmp = None
    try:
        if payload is not None:
            tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
            tmp.write(json.dumps(payload, ensure_ascii=False))
            tmp.close()
            cmd += ["--input", "@" + tmp.name]
        if write:
            cmd.append("--allow-write")
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              env=child_env(env_extra))
    except FileNotFoundError as exc:
        raise VeopsError(f"{cli()} not found: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise VeopsError(f"{action} timed out after {timeout}s") from exc
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
    if proc.returncode:
        raise VeopsError(f"{action} failed: {(proc.stderr or proc.stdout)[:600]}")
    try:
        body = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise VeopsError(f"{action} returned non-JSON: {proc.stdout[:300]}") from exc
    data = body.get("data") if isinstance(body, dict) else None
    return data if isinstance(data, dict) else {}
