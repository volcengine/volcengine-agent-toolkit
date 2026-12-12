"""Read-only host state probe for plan/verify phases."""
import json
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

PARAMS = json.loads(r'''__PARAMS_JSON__''')


def sh(cmd, timeout=30):
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.stdout.strip()
    except Exception as exc:
        return f"error:{type(exc).__name__}"


def unit(name):
    if not name:
        return {"state": "n/a"}
    return {"state": sh(["systemctl", "is-active", name]) or "unknown",
            "enabled": sh(["systemctl", "is-enabled", name])}


PATHS = PARAMS.get("paths", {})
out = {"app": unit(PARAMS.get("appService")), "tls": unit("logcollectord.service"),
       "metrics": unit(PATHS.get("agentUnit", "opc-metrics.service")),
       "proxy": unit(PATHS.get("proxyUnit", "opc-vmp-proxy.service"))}
binary = Path("/usr/local/logcollector/logcollector")
out["tls"]["version"] = sh([str(binary), "-v"]) if binary.exists() else ""
cfg = Path("/usr/local/logcollector/etc/logcollector.yml")
if cfg.exists():
    keep = ("role_provider", "role_name", "label", "level", "endpoint")
    out["tls"]["config"] = {line.split(":", 1)[0].strip(): line.split(":", 1)[1].strip()
                            for line in cfg.read_text().splitlines()
                            if ":" in line and line.split(":", 1)[0].strip() in keep}
out["metrics"]["prometheus"] = sh(["/usr/bin/prometheus", "--version"]).splitlines()[0] if Path("/usr/bin/prometheus").exists() else ""

out["metrics"]["targets"] = sh(["curl", "-sS", "-m", "4", f"http://127.0.0.1:{PARAMS.get('vmp',{}).get('agentPort',9093)}/api/v1/targets"])[:400]
dropin = Path(f"/etc/systemd/system/{PARAMS.get('appService','')}.d/20-opc-otel.conf")
dropin_text = dropin.read_text() if dropin.exists() else ""
out["apm"] = {"dropin": dropin.exists(),
              "endpointSet": False, "processMatches": False}
try:
    envfile = dropin.with_suffix(".env")
    expected = dict(line.split("=", 1) for line in envfile.read_text().splitlines() if "=" in line)
    expected = {key: json.loads(value) for key, value in expected.items() if key.startswith("OTEL_")}
    pid = int(sh(["systemctl", "show", "--property=MainPID", "--value", PARAMS["appService"]]))
    if pid <= 0:
        raise ValueError
    actual = dict(entry.split(b"=", 1) for entry in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
                  if b"=" in entry)
    actual = {key.decode(): value.decode() for key, value in actual.items() if key.startswith(b"OTEL_")}
    endpoint = actual.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")
    parts = urlsplit(endpoint)
    out["apm"].update(
        endpointSet=bool(endpoint),
        processMatches=bool(expected.get("OTEL_EXPORTER_OTLP_ENDPOINT"))
                       and f"EnvironmentFile={envfile}" in dropin_text
                       and all(actual.get(key) == value for key, value in expected.items())
                       and not any(key.startswith("OTEL_EXPORTER_OTLP_TRACES_") for key in actual),
        endpoint={"scheme": parts.scheme, "host": parts.hostname, "port": parts.port})
except (OSError, ValueError, KeyError):
    out["apm"]["error_code"] = "APM_PROCESS_ENV_UNAVAILABLE"
out["app"]["port_listening"] = bool(sh(["ss", "-H", "-ltn", f"sport = :{PARAMS['appPort']}"]))
print(json.dumps(out, ensure_ascii=False))
