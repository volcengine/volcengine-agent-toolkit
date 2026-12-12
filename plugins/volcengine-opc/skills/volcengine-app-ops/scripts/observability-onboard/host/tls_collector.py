"""Idempotent TLS LogCollector setup for an ECS host (runs as root via cloud assistant).

Fixes the two known installer traps:
  * role_provider must be the enum ECSRoleProvider (the literal `ecs` crashes the daemon)
  * level must be Info (Warn is rejected by this collector build)
"""
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

PARAMS = json.loads(r'''__PARAMS_JSON__''')
FORCE = os.environ.get("OBS_FORCE", "0") == "1"
START = time.time()
CFG_PATHS = [Path("/usr/local/logcollector/etc/logcollector.yml"),
             Path("/usr/local/filebeat-7.12.0/etc/filebeat.yml")]
DROPIN = Path("/etc/systemd/system/logcollectord.service.d/20-opc-limits.conf")
result = {"component": "tls-logcollector", "force": FORCE, "actions": []}


def sh(cmd, timeout=120, check=False):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and proc.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {(proc.stderr or proc.stdout)[:300]}")
    return proc


def active():
    return sh(["systemctl", "is-active", "logcollectord.service"]).stdout.strip()


def normalize() -> list[dict]:
    changes = []
    for path in CFG_PATHS:
        if not path.exists():
            continue
        text = path.read_text()
        updated, n_provider = re.subn(r"(?m)^(\s*role_provider:\s*)[^\s#]+\s*$", r"\1ECSRoleProvider", text)
        updated, n_level = re.subn(r"(?m)^(\s*level:\s*)(?:Warn|Debug|Error|Trace)\s*$", r"\1Info", updated)
        updated, n_role = re.subn(r"(?m)^(\s*role_name:\s*)[^\s#]+\s*$", rf"\g<1>{PARAMS['roleName']}", updated)
        updated, n_label = re.subn(r"(?m)^(\s*label:\s*)[^\s#]+\s*$", rf"\g<1>{PARAMS['label']}", updated)
        if updated != text:
            os.chmod(path, 0o600)
            path.write_text(updated)
            changes.append({"path": str(path), "provider_fixed": n_provider, "level_fixed": n_level,
                            "role_fixed": n_role, "label_fixed": n_label})
        os.chmod(path, 0o600)
    return changes


def config_ok() -> tuple[bool, str]:
    path = CFG_PATHS[0]
    if not path.exists():
        return False, "logcollector.yml missing"
    text = path.read_text()
    if "role_provider: ECSRoleProvider" not in text:
        return False, "role_provider not ECSRoleProvider"
    if f"role_name: {PARAMS['roleName']}" not in text:
        return False, "role_name mismatch"
    if f"label: {PARAMS['label']}" not in text:
        return False, "label mismatch"
    return True, "ok"


def download(url: str) -> bytes:
    """Fetch the official installer; urllib first, curl as a resolver fallback."""
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=25) as resp:
                data = resp.read(3_000_000)
            result["download_method"] = "urllib"
            return data
        except Exception as exc:
            last = exc
            result["download_attempts"] = attempt + 1
            time.sleep(2 + attempt * 2)
    target = "/tmp/opc-installer-download.sh"
    for attempt in range(2):
        proc = subprocess.run(["curl", "-fsS", "--max-time", "40", "--retry", "1", "-o", target, url],
                              capture_output=True, text=True)
        if proc.returncode == 0 and os.path.exists(target):
            data = Path(target).read_bytes()
            result["download_method"] = "curl"
            os.unlink(target)
            return data
        last = RuntimeError((proc.stderr or "curl failed").strip()[:200])
        time.sleep(3)
    print(json.dumps({**result, "status": "failed", "error_code": "INSTALLER_DOWNLOAD_FAILED",
                      "error": f"{type(last).__name__}: {last}",
                      "elapsedSeconds": round(time.time() - START, 1)}))
    raise SystemExit(1)


def install() -> None:
    url = PARAMS["installUrl"]
    data = download(url)
    assert b"--role_provider" in data, "installer script signature changed"
    path = Path("/opt/opc-observability/logcollector.sh")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.chmod(path, 0o700)
    result["installer_sha256"] = hashlib.sha256(data).hexdigest()
    args = ["bash", str(path), "install", "--region", PARAMS["region"], "--endpoint", PARAMS["endpoint"],
            "--role_provider", "ECSRoleProvider", "--role_name", PARAMS["roleName"],
            "--label", PARAMS["label"], "--cpu", PARAMS["cpu"], "--memory", PARAMS["memory"],
            "--level", "Info", "--enable_ecs_meta", "true",
            "--files_rotate_every_bytes", str(PARAMS["rotateBytes"]),
            "--files_keep_files", str(PARAMS["keepFiles"])]
    proc = sh(args, timeout=PARAMS["installTimeout"])
    result["installer_exit_code"] = proc.returncode
    if proc.returncode:
        # The installer can abort after writing config; normalisation below decides success.
        result["installer_output_tail"] = (proc.stdout + proc.stderr)[-600:]


installed = Path("/usr/local/logcollector/logcollector").exists()
state = active()
result["pre_state"] = {"installed": installed, "service": state}

if FORCE or not installed or state != "active":
    result["actions"].append("run-installer" if (FORCE or not installed) else "restart-inactive")
    if FORCE or not installed:
        install()

changes = normalize()
result["config_changes"] = changes
DROPIN.parent.mkdir(parents=True, exist_ok=True)
dropin_text = f"[Service]\nMemoryMax={PARAMS['memory']}\nCPUQuota={PARAMS['cpu']}\n"
if not DROPIN.exists() or DROPIN.read_text() != dropin_text:
    DROPIN.write_text(dropin_text)
    result["actions"].append("write-systemd-limits")
sh(["systemctl", "daemon-reload"], check=True)

ok, reason = config_ok()
if not ok:
    print(json.dumps({**result, "status": "failed", "error_code": "TLS_CONFIG_INVALID",
                      "error": reason, "elapsedSeconds": round(time.time() - START, 1)}))
    raise SystemExit(1)

restarted = False
if changes or result["actions"] or state != "active":
    sh(["systemctl", "restart", "logcollectord.service"], check=True)
    result["actions"].append("restart")
    restarted = True

samples = []
for _ in range(6 if restarted else 1):
    time.sleep(2)
    show = sh(["systemctl", "show", "logcollectord.service",
               "--property=ActiveState,SubState,ExecMainStatus,NRestarts,MemoryCurrent"]).stdout
    row = dict(item.split("=", 1) for item in show.splitlines() if "=" in item)
    samples.append(row)
    if row.get("ActiveState") != "active" or row.get("ExecMainStatus") not in ("0", None):
        break

stable = all(s.get("ActiveState") == "active" for s in samples) and len({s.get("NRestarts") for s in samples}) == 1
version = ""
binary = Path("/usr/local/logcollector/logcollector")
if binary.exists():
    version = sh([str(binary), "-v"]).stdout.strip()

status = "ready" if stable else "failed"
result.update({
    "status": status,
    "version": version,
    "service": samples[-1] if samples else {},
    "stability_samples": len(samples),
    "config_ok": ok,
    "elapsedSeconds": round(time.time() - START, 1),
})
if status != "ready":
    result.update({"error_code": "TLS_SERVICE_UNSTABLE", "error": "logcollectord did not stay active"})
print(json.dumps(result, ensure_ascii=False))
raise SystemExit(0 if status == "ready" else 1)
