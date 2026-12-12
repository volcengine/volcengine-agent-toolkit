"""Idempotent VMP metrics pipeline: prometheus agent -> loopback write bridge -> VMP workspace."""
import base64
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request

PARAMS = json.loads(r'''__PARAMS_JSON__''')
PROXY_B64 = "__PROXY_B64__"
FORCE = os.environ.get("OBS_FORCE", "0") == "1"
START = time.time()
PATHS = PARAMS["paths"]
BASE = PATHS["baseDir"]
PROXY_UNIT_NAME = PATHS["proxyUnit"]
AGENT_UNIT_NAME = PATHS["agentUnit"]
CONFIG_DIR = PATHS["configDir"]
DATA_DIR = PATHS["dataDir"]
result = {"component": "vmp-metrics", "force": FORCE, "actions": []}


def sh(cmd, timeout=180, check=False):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and proc.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {(proc.stderr or proc.stdout)[:300]}")
    return proc


def seconds(value, default: int = 30) -> int:
    """Parse a Prometheus duration such as ``30s`` / ``1m`` / ``500ms``."""
    text = str(value).strip().lower()
    try:
        if text.endswith("ms"):
            return max(1, int(float(text[:-2]) / 1000))
        if text.endswith("s"):
            return int(float(text[:-1]))
        if text.endswith("m"):
            return int(float(text[:-1]) * 60)
        return int(float(text))
    except ValueError:
        return default


def write_if_changed(path: str, content: str, mode: int, actions: list) -> bool:
    try:
        current = open(path).read()
    except FileNotFoundError:
        current = None
    if current != content:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as stream:
            stream.write(content)
        os.chmod(path, mode)
        actions.append(f"write:{os.path.basename(path)}")
        return True
    return False


def install_prometheus():
    """Use Debian packages where available, otherwise the official Linux release."""
    if os.path.exists("/usr/bin/prometheus"):
        return
    if shutil.which("apt-get"):
        policy = "/usr/sbin/policy-rc.d"
        owned = not os.path.exists(policy)
        if owned:
            with open(policy, "w") as stream:
                stream.write("#!/bin/sh\nexit 101\n")
            os.chmod(policy, 0o755)
        try:
            proc = subprocess.run(
                ["apt-get", "-o", "Acquire::Retries=0", "-o", "Acquire::http::Timeout=20",
                 "install", "-y", "--no-install-recommends", "prometheus"],
                env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"),
                capture_output=True, timeout=240,
            )
            if proc.returncode:
                raise RuntimeError("Prometheus package installation failed")
            result["actions"].append("apt-install-prometheus")
        finally:
            if owned:
                os.unlink(policy)
    else:
        version = PARAMS.get("prometheusVersion", "3.5.0")
        arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
        if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version) or not arch:
            raise RuntimeError("Unsupported Prometheus release version or host architecture")
        name = f"prometheus-{version}.linux-{arch}"
        url = f"https://github.com/prometheus/prometheus/releases/download/v{version}"
        with tempfile.TemporaryDirectory(prefix="opc-prometheus-") as temporary:
            archive = os.path.join(temporary, name + ".tar.gz")
            # HTTPS authenticates the official release; verify bytes before extraction.
            with urllib.request.urlopen(url + "/sha256sums.txt", timeout=30) as response:
                checksums = response.read().decode()
            expected = next((line.split()[0] for line in checksums.splitlines()
                             if len(line.split()) == 2
                             and line.split()[1].lstrip("*") == name + ".tar.gz"), None)
            if not expected or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
                raise RuntimeError("Official release checksum is missing")
            digest = hashlib.sha256()
            with urllib.request.urlopen(url + "/" + name + ".tar.gz", timeout=30) as response, open(archive, "wb") as target:
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    digest.update(chunk)
                    target.write(chunk)
            if digest.hexdigest() != expected.lower():
                raise RuntimeError("Prometheus release checksum mismatch")
            with tarfile.open(archive, "r:gz") as bundle:
                # Extract only regular binaries; never follow archive paths or links.
                for binary in ("prometheus", "promtool"):
                    member = bundle.getmember(f"{name}/{binary}")
                    if not member.isfile():
                        raise RuntimeError("Prometheus release binary is not a regular file")
                    staged = os.path.join(temporary, binary)
                    with bundle.extractfile(member) as source, open(staged, "wb") as target:
                        shutil.copyfileobj(source, target)
                    os.chmod(staged, 0o755)
                    shutil.copy2(staged, f"/usr/bin/{binary}")
        result["actions"].append(f"release-install-prometheus:{version}")
    if not os.path.exists("/usr/bin/prometheus"):
        raise RuntimeError("Prometheus executable is missing after installation")


def agent_flags(help_text):
    """Select the agent mode advertised by the installed executable."""
    if re.search(r"(?m)^\s*--(?:\[no-\])?agent(?:\s|$)", help_text):
        mode = "--agent"
    elif "--enable-feature" in help_text:
        mode = "--enable-feature=agent"
    else:
        raise RuntimeError("Prometheus executable does not support agent mode")
    for flag in ("--storage.agent.path", "--storage.agent.retention.max-time"):
        if flag not in help_text:
            raise RuntimeError("Prometheus executable does not support required agent storage flags")
    return mode


PROM = f"""global:
  scrape_interval: {PARAMS['scrapeInterval']}
scrape_configs:
  - job_name: {PARAMS['job']}
    scrape_timeout: 5s
    static_configs:
      - targets: ['127.0.0.1:{PARAMS['appPort']}']
        labels:
          service: {PARAMS['service']}
          instance_id: {PARAMS['instanceId']}
    metrics_path: {PARAMS['metricsPath']}
remote_write:
  - url: http://127.0.0.1:{PARAMS['proxyPort']}/api/v1/write
    remote_timeout: 15s
    queue_config:
      capacity: 1000
      max_shards: 1
      max_samples_per_send: 200
"""

PROXY_UNIT = f"""[Unit]
Description=OPC VMP instance credential write bridge
After=network-online.target
[Service]
ExecStart=/usr/bin/python3 -B {BASE}/vmp_proxy.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
MemoryMax=64M
CPUQuota=10%
UMask=0077
[Install]
WantedBy=multi-user.target
"""

AGENT_UNIT = f"""[Unit]
Description=OPC Prometheus metrics agent
After=network-online.target {PROXY_UNIT_NAME}
Requires={PROXY_UNIT_NAME}
[Service]
User=prometheus
Group=prometheus
ExecStart=/usr/bin/prometheus --config.file={CONFIG_DIR}/prometheus.yml __AGENT_MODE__ --storage.agent.path={DATA_DIR} --storage.agent.retention.max-time=1h --web.listen-address=127.0.0.1:{PARAMS['vmp']['agentPort']}
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths={DATA_DIR}
MemoryMax=256M
CPUQuota=20%
[Install]
WantedBy=multi-user.target
"""

os.makedirs(BASE, exist_ok=True)
proxy_changed = write_if_changed(f"{BASE}/vmp_proxy.py", base64.b64decode(PROXY_B64).decode(), 0o600, result["actions"])

# write probe first: proves instance-role credentials and the VMP workspace accept writes
spec = importlib.util.spec_from_file_location("proxy", f"{BASE}/vmp_proxy.py")
proxy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy)
probe = proxy.forward(b"\x00")
result["vmp_write_probe"] = probe
if probe not in (200, 204):
    print(json.dumps({**result, "status": "failed", "error_code": "VMP_WRITE_REJECTED",
                      "error": f"VMP write probe returned HTTP {probe}",
                      "elapsedSeconds": round(time.time() - START, 1)}))
    raise SystemExit(1)

try:
    install_prometheus()
    help_result = sh(["/usr/bin/prometheus", "--help"], check=True)
    AGENT_UNIT = AGENT_UNIT.replace("__AGENT_MODE__", agent_flags(help_result.stdout + help_result.stderr))
    if sh(["getent", "group", "prometheus"]).returncode:
        sh(["groupadd", "--system", "prometheus"], check=True)
    if sh(["id", "-u", "prometheus"]).returncode:
        sh(["useradd", "--system", "--gid", "prometheus", "--no-create-home",
            "--shell", "/sbin/nologin", "prometheus"], check=True)
except Exception:
    print(json.dumps({**result, "status": "failed", "error_code": "PROMETHEUS_INSTALL_FAILED",
                      "error": "Prometheus installation or agent flags unavailable; check official release access and host compatibility",
                      "elapsedSeconds": round(time.time() - START, 1)}))
    raise SystemExit(1)

changed = proxy_changed
changed |= write_if_changed(f"{CONFIG_DIR}/prometheus.yml", PROM, 0o644, result["actions"])
changed |= write_if_changed(f"/etc/systemd/system/{PROXY_UNIT_NAME}", PROXY_UNIT, 0o644, result["actions"])
changed |= write_if_changed(f"/etc/systemd/system/{AGENT_UNIT_NAME}", AGENT_UNIT, 0o644, result["actions"])
os.makedirs(DATA_DIR, exist_ok=True)
sh(["chown", "prometheus:prometheus", DATA_DIR], check=True)
sh(["systemctl", "daemon-reload"], check=True)
sh(["systemctl", "enable", PROXY_UNIT_NAME, AGENT_UNIT_NAME], check=True)

states = {name: sh(["systemctl", "is-active", name]).stdout.strip()
          for name in (PROXY_UNIT_NAME, AGENT_UNIT_NAME)}
if changed or FORCE or any(v != "active" for v in states.values()):
    sh(["systemctl", "restart", PROXY_UNIT_NAME, AGENT_UNIT_NAME], check=True)
    result["actions"].append("restart")

# A freshly started agent reports health "unknown" until its first scrape
# completes, so the readiness window must exceed one scrape interval. Polling
# every 2s keeps the warm path short.
targets = []
wait_seconds = max(30, seconds(PARAMS.get("scrapeInterval")) + 30)
deadline = time.time() + wait_seconds
while time.time() < deadline:
    time.sleep(2)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PARAMS['vmp']['agentPort']}/api/v1/targets", timeout=4) as resp:
            data = json.load(resp)
        targets = [{"scrapeUrl": t.get("scrapeUrl"), "health": t.get("health")}
                   for t in (data.get("data", {}).get("activeTargets", []) or [])]
        if targets and all(t["health"] == "up" for t in targets):
            break
    except Exception:
        pass

states = {name: sh(["systemctl", "is-active", name]).stdout.strip()
          for name in (PROXY_UNIT_NAME, AGENT_UNIT_NAME)}
healthy = bool(targets) and all(t["health"] == "up" for t in targets) and all(v == "active" for v in states.values())
version = sh(["/usr/bin/prometheus", "--version"]).stdout.splitlines()[0] if os.path.exists("/usr/bin/prometheus") else ""
result.update({
    "status": "ready" if healthy else "failed",
    "waitSeconds": wait_seconds,
    "prometheus": version,
    "targets": targets,
    "systemd": states,
    "elapsedSeconds": round(time.time() - START, 1),
})
if not healthy:
    result.update({"error_code": "METRICS_TARGET_DOWN",
                   "error": f"scrape target not up after {wait_seconds}s or service inactive: {targets}"})
print(json.dumps(result, ensure_ascii=False))
raise SystemExit(0 if healthy else 1)
