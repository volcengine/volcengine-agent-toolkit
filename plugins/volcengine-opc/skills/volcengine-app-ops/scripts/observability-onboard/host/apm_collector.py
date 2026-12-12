"""Point the app's existing OpenTelemetry exporter at APMPlus.

APMPlus accepts OTLP/HTTP at
``https://apmplus-<region>.volces.com/server_collect/third_party/open_telemetry/v2/<appKey>``
where the workspace AppKey travels in the path. The application already owns an
OpenTelemetry SDK, so onboarding uses a private environment file and systemd drop-in: no host agent,
no second ingestion protocol and no IAM policy for a local forwarder.
Explicit gRPC configuration uses the workspace AppKey header, not a URL path.
"""
import json
import os
import re
import shlex
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

PARAMS = json.loads(r'''__PARAMS_JSON__''')
FORCE = os.environ.get("OBS_FORCE", "0") == "1"
START = time.time()
UNIT = PARAMS.get("appService") or ""
DROPIN = Path(f"/etc/systemd/system/{UNIT}.d/20-opc-otel.conf")
ENVFILE = DROPIN.with_suffix(".env")
result = {"component": "apmplus-export", "force": FORCE, "actions": [], "unit": UNIT}


def sh(cmd, timeout=60):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def fail(code: str, message: str):
    result.update({"status": "failed", "error_code": code, "error": message,
                   "elapsedSeconds": round(time.time() - START, 1)})
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(1)


def endpoint_base(params: dict) -> str:
    """Return the OTLP base URL without the workspace AppKey."""
    base = (params.get("endpoint") or "").rstrip("/")
    if params.get("protocol", "http/protobuf") == "grpc":
        return base
    if base.endswith("/v1/traces"):
        base = base[:-len("/v1/traces")]
    key = params.get("appKey") or ""
    if key and base.endswith("/" + key):
        base = base[: -(len(key) + 1)]
    return base


def otlp_endpoint(params: dict) -> str:
    if params.get("protocol", "http/protobuf") == "grpc":
        return endpoint_base(params)
    return f"{endpoint_base(params)}/{params['appKey']}"


def redact(url: str, key: str) -> str:
    return url.replace(key, "***") if key else url


def environment_values(params: dict) -> dict:
    endpoint = otlp_endpoint(params)
    service = params["service"]
    instance = params.get("instanceId", "")
    workspace = params.get("workspace", "default")
    attrs = f"apmplus.workspace={workspace}"
    if instance:
        attrs += f",service.instance.id={instance}.{service}"
    protocol = params.get("protocol", "http/protobuf")
    values = {"OTEL_SERVICE_NAME": service, "OTEL_EXPORTER_OTLP_ENDPOINT": endpoint,
              "OTEL_EXPORTER_OTLP_PROTOCOL": protocol, "OTEL_RESOURCE_ATTRIBUTES": attrs}
    if protocol == "grpc":
        values["OTEL_EXPORTER_OTLP_HEADERS"] = f"x-byteapm-appkey={params['appKey']}"
    return values


def environment_text(params: dict) -> str:
    # Quote values using systemd EnvironmentFile syntax, not shell interpolation.
    return "".join(f"{key}=" + json.dumps(value, ensure_ascii=False) + "\n"
                   for key, value in environment_values(params).items())


def write_environment(params: dict) -> bool:
    text = environment_text(params)
    changed = not ENVFILE.exists() or ENVFILE.read_text() != text
    if changed:
        ENVFILE.parent.mkdir(parents=True, exist_ok=True)
        # Set private permissions before writing AppKey-bearing content.
        descriptor = os.open(ENVFILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(text)
        result["actions"].append("write:20-opc-otel.env")
    os.chmod(ENVFILE, 0o600)
    return changed


def dropin_text(params: dict) -> str:
    path = f"/etc/systemd/system/{params['appService']}.d/20-opc-otel.env"
    return f"[Service]\nEnvironmentFile={path}\n"


def conflicting_keys(unit_text: str, environment_files: str) -> list:
    """Inspect sources in memory; return variable names, never values or paths."""
    keys = set()
    source = ""
    section = ""
    for line in unit_text.splitlines():
        line = line.strip()
        if line.startswith("# /"):
            source = line[2:]
            section = ""
        elif line.startswith("["):
            section = line.strip()
        elif source != str(DROPIN) and section == "[Service]" and line.startswith("Environment="):
            for assignment in shlex.split(line.split("=", 1)[1]):
                key = assignment.split("=", 1)[0]
                if key.startswith("OTEL_"):
                    keys.add(key)
    # systemctl show expands unit specifiers and reports each file's optionality.
    entries = re.findall(r"(.*?) \(ignore_errors=(yes|no)\)(?: |$)", environment_files.strip())
    if environment_files.strip() and not entries:
        raise ValueError("Unsupported EnvironmentFiles format")
    for raw_path, optional in entries:
        path_text = raw_path.strip()
        path_text = re.sub(r"\\x([0-9a-fA-F]{2})",
                           lambda match: chr(int(match[1], 16)), path_text)
        if path_text.startswith('"') and path_text.endswith('"'):
            path_text = path_text[1:-1]
        path = Path(path_text)
        if path == ENVFILE:
            continue
        if optional == "yes" and not path.exists():
            continue
        for match in re.finditer(r"^\s*(OTEL_[A-Za-z0-9_]+)\s*=", path.read_text(), re.M):
            keys.add(match[1])
    return sorted(keys)


def process_environment(params: dict) -> dict:
    """Check the systemd main process without returning credentials or URL paths."""
    pid = sh(["systemctl", "show", "--property=MainPID", "--value", params["appService"]])
    if pid.returncode or not pid.stdout.strip().isdigit() or int(pid.stdout.strip()) <= 0:
        raise ValueError("No application process")
    values = {}
    for entry in Path(f"/proc/{int(pid.stdout.strip())}/environ").read_bytes().split(b"\0"):
        key, separator, value = entry.partition(b"=")
        if separator and key.startswith(b"OTEL_"):
            values[key.decode()] = value.decode()
    expected = environment_values(params)
    endpoint = values.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")
    parts = urlsplit(endpoint if "://" in endpoint else "//" + endpoint)
    return {"matches": all(values.get(key) == value for key, value in expected.items())
                      and not any(key.startswith("OTEL_EXPORTER_OTLP_TRACES_") for key in values),
            "endpoint": {"scheme": parts.scheme, "host": parts.hostname, "port": parts.port}}


def validate(params: dict) -> str:
    if not params.get("appService"):
        return "APM_APP_UNIT_MISSING"
    if not re.fullmatch(r"[A-Za-z0-9_.@:-]+\.service", params["appService"]):
        return "APM_APP_UNIT_MISSING"
    if not params.get("appKey"):
        return "APM_APPKEY_MISSING"
    if not endpoint_base(params):
        return "APM_ENDPOINT_MISSING"
    protocol = params.get("protocol", "http/protobuf")
    if protocol not in ("grpc", "http/protobuf"):
        return "APM_OTLP_CONFIG_INVALID"
    base = endpoint_base(params)
    try:
        parts = urlsplit(base if "://" in base else "//" + base)
        port = parts.port
        if not parts.hostname or parts.query or parts.fragment or parts.username or parts.password:
            return "APM_OTLP_CONFIG_INVALID"
        if protocol == "grpc":
            if parts.scheme not in ("", "http", "https") or parts.path not in ("", "/") or port == 4318:
                return "APM_OTLP_CONFIG_INVALID"
        elif parts.scheme not in ("http", "https") or port == 4317:
            return "APM_OTLP_CONFIG_INVALID"
    except ValueError:
        return "APM_OTLP_CONFIG_INVALID"
    return ""


def probe(params: dict) -> int:
    """Send one OTLP/HTTP span; a 2xx proves the endpoint and AppKey work."""
    now = int(time.time())
    body = {
        "resourceSpans": [{
            "resource": {"attributes": [
                {"key": "service.name", "value": {"stringValue": params["service"]}},
                {"key": "apmplus.workspace", "value": {"stringValue": params.get("workspace", "default")}},
            ]},
            "scopeSpans": [{"scope": {"name": "opc-onboard"}, "spans": [{
                "traceId": uuid.uuid4().hex,
                "spanId": uuid.uuid4().hex[:16],
                "name": "opc.probe",
                "kind": 2,
                "startTimeUnixNano": f"{now}000000000",
                "endTimeUnixNano": f"{now}100000000",
            }]}],
        }],
    }
    req = urllib.request.Request(otlp_endpoint(params) + "/v1/traces",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=int(params.get("probeTimeout", 15))) as resp:
        return resp.status


def app_warmup(params: dict):
    """Hit the app once so its own SDK exports a span, not only our probe.

    systemd reports the unit active before the app binds its port, so retry until
    the warm-up deadline instead of firing a single request into a closed socket.
    """
    port = params.get("appPort")
    if not port:
        return None, "no appPort"
    url = f"http://127.0.0.1:{port}{params.get('healthPath') or '/'}"
    timeout = int(params.get("warmupTimeout", 10))
    deadline = time.time() + timeout
    last = "timeout"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                resp.read(64)
                return resp.status, ""
        except urllib.error.HTTPError as exc:
            return exc.code, f"HTTP {exc.code}"
        except Exception as exc:
            last = type(exc).__name__
            time.sleep(0.5)
    return None, last[:200]


code = validate(PARAMS)
if code:
    fail(code, {"APM_APP_UNIT_MISSING": "context.app.serviceUnit is required to configure OTLP export",
                "APM_APPKEY_MISSING": "APMPlus workspace AppKey is required; check the workspace name",
                "APM_ENDPOINT_MISSING": "APMPlus OTLP endpoint is required",
                "APM_OTLP_CONFIG_INVALID": "OTLP protocol, endpoint port and path must agree"}[code])

if PARAMS.get("prepareOnly"):
    write_environment(PARAMS)
    result.update({"status": "prepared", "environmentFile": str(ENVFILE),
                   "dataVerified": False, "elapsedSeconds": round(time.time() - START, 1)})
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0)

try:
    unit_config = sh(["systemctl", "cat", UNIT])
    files = sh(["systemctl", "show", "--property=EnvironmentFiles", "--value", UNIT])
    if unit_config.returncode or files.returncode:
        raise ValueError("Cannot inspect environment sources")
    conflicts = conflicting_keys(unit_config.stdout, files.stdout)
except (OSError, ValueError, subprocess.SubprocessError):
    fail("APM_ENV_INSPECTION_FAILED", "Cannot inspect application environment sources safely")
if conflicts:
    fail("APM_ENV_CONFLICT", "Move duplicate observation variables to the managed environment file: "
         + ", ".join(conflicts))

text = dropin_text(PARAMS)
current = DROPIN.read_text() if DROPIN.exists() else ""
env_changed = write_environment(PARAMS)
changed = current != text or env_changed
if changed:
    DROPIN.parent.mkdir(parents=True, exist_ok=True)
    DROPIN.write_text(text)
    result["actions"].append("write:20-opc-otel.conf")
os.chmod(DROPIN, 0o600)

state = sh(["systemctl", "is-active", UNIT]).stdout.strip()
if changed or FORCE or state != "active":
    if sh(["systemctl", "daemon-reload"]).returncode or sh(["systemctl", "restart", UNIT]).returncode:
        fail("APM_APP_RESTART_FAILED", "Application daemon-reload or restart failed")
    result["actions"].append("restart")
    deadline = time.time() + int(PARAMS.get("startTimeout", 30))
    while time.time() < deadline:
        if sh(["systemctl", "is-active", UNIT]).stdout.strip() == "active":
            break
        time.sleep(1)

state = sh(["systemctl", "is-active", UNIT]).stdout.strip()
result["unitActive"] = state == "active"
if state != "active":
    fail("APM_APP_UNIT_INACTIVE", f"{UNIT} is {state or 'unknown'} after OTLP configuration")

try:
    result["processEnvironment"] = process_environment(PARAMS)
except (OSError, ValueError, subprocess.SubprocessError):
    fail("APM_PROCESS_ENV_UNAVAILABLE", "Cannot verify the application's actual environment")
if not result["processEnvironment"]["matches"]:
    fail("APM_PROCESS_ENV_MISMATCH", "Actual application OTLP configuration differs from the managed values")

status = None
if PARAMS.get("protocol", "http/protobuf") != "grpc":
    try:
        status = probe(PARAMS)
    except Exception as exc:
        fail("APM_ENDPOINT_PROBE_FAILED",
             f"{type(exc).__name__}: OTLP endpoint probe failed")

warmup_http, warmup_error = app_warmup(PARAMS)
result["appWarmupHttp"] = warmup_http
if warmup_error:
    result["appWarmupError"] = warmup_error

result.update({
    "status": "ready" if status is None or 200 <= status < 300 else "failed",
    "probeHttp": status,
    "dataVerified": False,
    "dropin": str(DROPIN),
    "endpoint": result["processEnvironment"]["endpoint"],
    "elapsedSeconds": round(time.time() - START, 1),
})
if status is not None and not 200 <= status < 300:
    fail("APM_ENDPOINT_PROBE_FAILED", f"OTLP probe returned HTTP {status}")
print(json.dumps(result, ensure_ascii=False))
