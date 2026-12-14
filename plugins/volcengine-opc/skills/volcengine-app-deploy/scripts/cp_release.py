#!/usr/bin/env python3
"""Deploy initial TOS, test public text separately, then trigger CP last."""
import argparse
import copy
import fcntl
import hashlib
import json
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import socket
import stat
import tempfile
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_WEBHOOK_ATTEMPTS = 2
MAX_FUNCTIONAL_BYTES = 65536


class ReleaseError(Exception):
    """An error whose message is safe to print."""

    def __init__(self, message, diagnostics=None):
        super().__init__(message)
        self.diagnostics = diagnostics


def normalize_identity_ids(value):
    """Convert CP identity fields to JSON integers without mutating caller data."""
    if isinstance(value, list):
        return [normalize_identity_ids(item) for item in value]
    if not isinstance(value, dict):
        return value
    normalized = {}
    for key, child in value.items():
        if key in ("AccountId", "UserId"):
            if isinstance(child, str) and re.fullmatch(r"[0-9]+", child):
                child = int(child)
            if type(child) is not int or child < (1 if key == "AccountId" else 0):
                raise ReleaseError(key + " must be a JSON integer; AccountId>0 and UserId>=0.")
            normalized[key] = child
        else:
            normalized[key] = normalize_identity_ids(child)
    return normalized


class ExecutionTrace:
    """Record operation names and elapsed time without arguments or responses."""

    def __init__(self):
        self.started_at = time.time()
        self.started = time.perf_counter()
        self.steps = []

    def run(self, name, operation):
        started = time.perf_counter()
        step = {"name": name, "start_seconds": round(started - self.started, 6),
                "status": "failed"}
        try:
            result = operation()
            step["status"] = "completed"
            return result
        finally:
            step["duration_seconds"] = round(time.perf_counter() - started, 6)
            self.steps.append(step)

    def reuse(self, name):
        self.steps.append({"name": name, "start_seconds": round(time.perf_counter() - self.started, 6),
                           "duration_seconds": 0, "status": "reused"})

    def snapshot(self, status):
        return {"status": status, "started_at": self.started_at, "finished_at": time.time(),
                "duration_seconds": round(time.perf_counter() - self.started, 6),
                "scope": "current phase only; initial TOS functional proof and pipeline artifact are distinct",
                "steps": self.steps}


def save(path, value):
    """Atomically persist private state without exposing webhook responses."""
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def url(value, local=False):
    parts = urlsplit(value)
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username or parts.password or parts.fragment
            or (parts.scheme != "https" and not local)):
        raise ReleaseError("Invalid URL: HTTPS required except for application HTTP entrances.")
    return value


def validate_no_credentials(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if re.search(r"(?i)(password|secret|token|accesskey|apikey|authorization)", key):
                if child not in (None, ""):
                    raise ReleaseError("Credential values must not be included in CP request configuration.")
            validate_no_credentials(child)
    elif isinstance(value, list):
        for child in value:
            validate_no_credentials(child)
    elif isinstance(value, str) and re.search(
            r"(?i)(AKLT[A-Za-z0-9]{12,}|Bearer\s+\S+|-----BEGIN .*PRIVATE KEY)", value):
        raise ReleaseError("Credential-like content found in CP request configuration.")


def public_origin(target):
    parts = urlsplit(url(target, local=True))
    host = parts.hostname.lower().rstrip(".")
    if parts.query or not re.fullmatch(r"[a-z0-9.-]+", host):
        raise ReleaseError("Public functional URLs must not contain queries or credentials.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if ("." not in host or host.endswith((".localhost", ".local", ".internal"))
                or host == "localhost"):
            raise ReleaseError("Functional testing requires a public application origin.")
    else:
        if not address.is_global:
            raise ReleaseError("Functional testing requires a public application origin.")
    return parts.scheme, host, parts.port or (443 if parts.scheme == "https" else 80)


def payload_signature(path):
    """Inspect metadata only; only the independent test phase reads request bytes."""
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or not 0 < info.st_size <= MAX_FUNCTIONAL_BYTES):
            raise ValueError()
        return {key: getattr(info, "st_" + key) for key in
                ("dev", "ino", "size", "mtime_ns", "ctime_ns")}
    except (OSError, ValueError):
        raise ReleaseError("Functional payload must be an owned private regular JSON file (max 64 KiB).") from None


def functional_config(config):
    test = config.get("functional_test")
    if (not isinstance(test, dict) or set(test) != {
            "request_url", "method", "payload_file", "response_text_path", "timeout_seconds"}):
        raise ReleaseError("functional_test requires request_url/method/payload_file/response_text_path/timeout_seconds.")
    if test["method"] != "POST":
        raise ReleaseError("Functional testing requires one real JSON POST operation.")
    if public_origin(test["request_url"]) != public_origin(config["app_url"]):
        raise ReleaseError("Functional URL must match the actual public application origin.")
    request_path = urlsplit(test["request_url"]).path.rstrip("/").lower()
    if (not request_path or request_path == urlsplit(config["app_url"]).path.rstrip("/").lower()
            or re.search(r"(^|/)(health|healthz|ready|readyz|live|livez|metrics|mock)(/|$)", request_path)):
        raise ReleaseError("Functional URL must be a business API, not a health or mock endpoint.")
    if (not isinstance(test["response_text_path"], str)
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*",
                                test["response_text_path"])):
        raise ReleaseError("response_text_path must name concrete JSON object properties.")
    if type(test["timeout_seconds"]) is not int or not 1 <= test["timeout_seconds"] <= 120:
        raise ReleaseError("Functional timeout must be between 1 and 120 seconds.")
    if not isinstance(test["payload_file"], str) or not Path(test["payload_file"]).is_absolute():
        raise ReleaseError("Functional payload_file must be an absolute private file path.")
    path = Path(test["payload_file"])
    return test, path, payload_signature(path)


def functional_binding(config, state, signature):
    return hashlib.sha256(json.dumps({
        "fingerprint": state["fingerprint"], "app_id": state.get("app_id"),
        "workspace_id": state.get("workspace_id"),
        "initial_version": config["managed_app_request"]["BasicConfig"]["VersionNumber"],
        "functional_test": config["functional_test"], "payload_signature": signature,
    }, sort_keys=True).encode()).hexdigest()


def require_functional_pass(config, state):
    _, _, signature = functional_config(config)
    proof = state.get("functional_test")
    if (not isinstance(proof, dict) or proof.get("status") != "passed"
            or proof.get("text_nonempty") is not True
            or type(proof.get("http_status")) is not int or not 200 <= proof["http_status"] < 300
            or proof.get("binding") != functional_binding(config, state, signature)
            or not re.fullmatch(r"[0-9a-f]{64}", str(proof.get("request_sha256", "")))
            or not re.fullmatch(r"[0-9a-f]{64}", str(proof.get("response_sha256", "")))
            or type(proof.get("finished_at")) not in (int, float)
            or not 0 < proof["finished_at"] <= time.time()
            or type(state.get("application_ready_at")) not in (int, float)
            or proof["finished_at"] < state["application_ready_at"]):
        raise ReleaseError("Missing, failed, unknown or stale public functional proof; webhook blocked.")
    return proof


def functional_http(test, payload):
    """One bounded real request; no redirects, retry, response logging or secrets."""
    origin = public_origin(test["request_url"])
    try:
        addresses = socket.getaddrinfo(origin[1], origin[2], type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
            raise ReleaseError("Functional application origin resolved to a non-public address.")
        request = Request(test["request_url"], data=payload,
                          headers={"Content-Type": "application/json"}, method="POST")
        with build_opener(NoRedirect).open(request, timeout=test["timeout_seconds"]) as response:
            status = response.status
            content = response.read(MAX_FUNCTIONAL_BYTES + 1)
    except HTTPError as error:
        status = error.code
        error.close()
        return {"http_status": status, "text_nonempty": False}
    except (URLError, OSError, ValueError):
        raise ReleaseError("Functional HTTP outcome unknown; do not resend automatically.") from None
    result = {"http_status": status, "text_nonempty": False,
              "response_sha256": hashlib.sha256(content).hexdigest()}
    if not 200 <= status < 300 or len(content) > MAX_FUNCTIONAL_BYTES:
        return result
    try:
        value = json.loads(content)
        if isinstance(value, dict) and (value.get("error") or value.get("Error")
                                        or value.get("success") is False):
            return result
        for key in test["response_text_path"].split("."):
            value = value.get(key) if isinstance(value, dict) else None
        result["text_nonempty"] = isinstance(value, str) and bool(value.strip())
    except (ValueError, UnicodeError):
        pass
    return result


def test_application(config, state, state_path, trace):
    test, path, signature = functional_config(config)
    if state.get("pending") or state.get("webhook_requested_at"):
        raise ReleaseError("Functional test cannot run during an uncertain write or after pipeline trigger.")
    if not state.get("application_ready_at") or not state.get("app_id"):
        raise ReleaseError("Deploy initial TOS to application_ready before functional testing.")
    if state.get("functional_test") is not None:
        proof = require_functional_pass(config, state)
        trace.reuse("PublicFunctionalText")
        return {"status": "functional_passed", "functional_test": proof}
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as stream:
            if payload_signature(path) != signature:
                raise ValueError()
            payload = stream.read(MAX_FUNCTIONAL_BYTES + 1)
        if len(payload) != signature["size"] or payload_signature(path) != signature:
            raise ValueError()
        data = json.loads(payload)
        if not isinstance(data, dict) or not data:
            raise ValueError()
        validate_no_credentials(data)
    except (OSError, ValueError, UnicodeError, ReleaseError):
        raise ReleaseError("Invalid or credential-bearing private functional JSON payload; no request sent.") from None
    proof = {"status": "pending", "binding": functional_binding(config, state, signature),
             "request_sha256": hashlib.sha256(payload).hexdigest(), "started_at": time.time()}
    state["functional_test"] = proof
    save(state_path, state)
    try:
        result = trace.run("PublicFunctionalText", lambda: functional_http(test, payload))
    except Exception:
        proof.update(status="unknown", finished_at=time.time())
        save(state_path, state)
        raise ReleaseError("Functional outcome unknown; saved pending request must not be resent.") from None
    proof.update(result, status="passed" if result["text_nonempty"] else "failed", finished_at=time.time())
    save(state_path, state)
    require_functional_pass(config, state)
    return {"status": "functional_passed", "functional_test": proof}


def validate_initial_host_config(config):
    """Check the existing host contract only before a new release can write."""
    app = config.get("managed_app_request", {})
    advanced = app.get("AdvancedConfig", {})
    if not isinstance(advanced, dict):
        raise ReleaseError("managed_app_request.AdvancedConfig must be an object.")
    for key in ("ExecUser", "BinaryDownloadPath"):
        value = advanced.get(key)
        if (not isinstance(value, str) or not value.strip()
                or any(char in value for char in "<>\r\n\0")):
            raise ReleaseError("managed_app_request.AdvancedConfig." + key
                               + " must be an explicit actual value before CP creation.")
    download = advanced["BinaryDownloadPath"]
    if not download.startswith("/") or download.strip("/") == "":
        raise ReleaseError("AdvancedConfig.BinaryDownloadPath must be an absolute, non-root host download directory.")
    for key in ("StartConfig", "StopConfig"):
        section = advanced.get(key)
        script = section.get("CustomScript") if isinstance(section, dict) else None
        content = script.get("Content") if isinstance(script, dict) else None
        if not isinstance(content, str) or not content.strip() or re.fullmatch(r"\s*<[^>\n]+>\s*", content):
            raise ReleaseError("AdvancedConfig." + key + ".CustomScript.Content must contain the actual script.")
        if key == "StartConfig" and section.get("Type") != "CustomScript":
            raise ReleaseError("AdvancedConfig.StartConfig.Type must be CustomScript for this host release.")
    try:
        parts = urlsplit(url(config["app_url"], local=True))
        port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)
        if not 1 <= port <= 65535:
            raise ValueError()
    except ValueError:
        raise ReleaseError("app_url must have a valid application port.") from None
    # Only explicit CP declarations, never ports inferred from arbitrary shell.
    variables = advanced.get("EnvVariables", [])
    if isinstance(variables, list):
        for variable in variables:
            if not isinstance(variable, dict) or variable.get("Key") not in ("PORT", "APP_PORT"):
                continue
            value = variable.get("Value")
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]+", value) or not 1 <= int(value) <= 65535:
                raise ReleaseError("AdvancedConfig.EnvVariables " + variable["Key"] + " must be a port string.")
            if int(value) != port:
                raise ReleaseError("app_url effective port differs from AdvancedConfig.EnvVariables "
                                   + variable["Key"] + "; align runtime and Terraform app_port before CP creation.")


def planned_config(config):
    """Resolve local placeholders without inventing cloud resource identifiers."""
    config = normalize_identity_ids(copy.deepcopy(config))
    if config.get("fresh_release") is not True:
        raise ReleaseError("Every delivery requires fresh_release=true for new CP resources.")
    for key in ("workspace_request", "host_group_request", "managed_app_request"):
        if not isinstance(config.get(key), dict) or not config[key]:
            raise ReleaseError("Fresh release requires a new resource request: " + key)
    if (any(config.get(key) for key in ("workspace_id", "host_group_id", "app_id"))
            or config.get("pipeline", {}).get("id")):
        raise ReleaseError("Fresh release cannot reuse CP IDs or a pipeline ID.")
    if (not config.get("artifact_repository_request")
            and not config.get("pipeline", {}).get("artifact", {}).get("repo")):
        raise ReleaseError("Release requires an artifact repository request or an existing repository.")
    for request, identifier in (("workspace_request", "workspace_id"),
                                ("host_group_request", "host_group_id")):
        if config.get(request):
            if config.get(identifier):
                raise ReleaseError("Choose creation or reuse for " + identifier)
            config[identifier] = "<created-" + identifier + ">"
    artifact = config.get("pipeline", {}).get("artifact", {})
    instance = config.get("artifact_instance_create")
    if instance is not None:
        if artifact.get("instance"):
            raise ReleaseError("Choose artifact instance creation or reuse.")
        for key in ("service", "action", "version", "endpoint", "body", "id_path"):
            if not instance.get(key):
                raise ReleaseError("Artifact instance creation needs a verified API contract: " + key)
        for key in ("service", "action", "version", "endpoint"):
            if not re.fullmatch(r"[A-Za-z0-9_.-]+", instance[key]):
                raise ReleaseError("Invalid artifact instance API contract.")
        if not isinstance(instance["body"], dict) or not isinstance(instance["id_path"], str):
            raise ReleaseError("Artifact instance body/id_path must be an object/string.")
        artifact["instance"] = "<created-artifact-instance>"
    repository = config.get("artifact_repository_request")
    if repository is not None:
        if artifact.get("repo"):
            raise ReleaseError("Choose artifact repository creation or reuse.")
        if (not re.fullmatch(r"[a-z0-9-]{3,30}", repository.get("Name", ""))
                or repository.get("Format") != "Generic" or repository.get("Mode") != "Hosted"
                or repository.get("WritePolicy") not in ("Once", "Allow")
                or not isinstance(repository.get("Public"), bool)):
            raise ReleaseError("Repository needs Name, Generic/Hosted, Once/Allow and boolean Public.")
        artifact["repo"] = "https://pending.invalid/repository"
    workspace = config.get("workspace_request")
    if workspace is not None:
        if (not workspace.get("Name") or workspace.get("Visibility") != "Specified"
                or not isinstance(workspace.get("VisibleUsers"), list) or not workspace["VisibleUsers"]):
            raise ReleaseError("Workspace needs Name, Specified visibility and actual VisibleUsers.")
        users = workspace["VisibleUsers"]
        if (not all(isinstance(user, dict) and str(user.get("AccountId", "")).isdigit()
                    and int(user["AccountId"]) > 0 and str(user.get("UserId", "")).isdigit()
                    for user in users)
                or not any(str(user["UserId"]) == "0" for user in users)):
            raise ReleaseError("VisibleUsers must include the actual owner (UserId=0) and executor.")
    group = config.get("host_group_request")
    if group is not None:
        if not all(group.get(key) for key in ("Name", "UId", "EcsRegion", "EcsVpcId", "HostEcsList")):
            raise ReleaseError("Host group needs Name/UId/EcsRegion/EcsVpcId/HostEcsList.")
        if group.get("Type") != "Ecs" or not isinstance(group["HostEcsList"], list):
            raise ReleaseError("Host group must use Type=Ecs and an explicit ECS list.")
        if (not re.fullmatch(r"[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?", group["UId"])
                or len(group["HostEcsList"]) > 100):
            raise ReleaseError("Host group needs a valid lowercase UId and at most 100 ECS hosts.")
        if not all(isinstance(host, dict) and all(host.get(key) for key in
                   ("EcsId", "EcsName", "OsType")) for host in group["HostEcsList"]):
            raise ReleaseError("Each host needs actual EcsId/EcsName/OsType.")
    app = config.get("managed_app_request")
    if app and (workspace or group):
        if config.get("app_id"):
            raise ReleaseError("New workspace/host group requires a new managed application.")
        app["WorkspaceId"] = config.get("workspace_id")
        if group:
            app["EnvConfig"]["DeployResourceId"] = config["host_group_id"]
            app["EnvConfig"]["EcsIds"] = [host["EcsId"] for host in group["HostEcsList"]]
    if workspace and (config.get("app_id") or config.get("pipeline", {}).get("id")):
        raise ReleaseError("A new workspace requires new application and pipeline IDs.")
    return config


def prepare(config, *, resolved=False):
    validate_no_credentials(config)
    # Resolved IDs are only passed internally after this invocation's creation steps.
    config = copy.deepcopy(config) if resolved else planned_config(config)
    try:
        import yaml
    except ImportError:
        raise ReleaseError("Install PyYAML with this interpreter before running the script.") from None
    for key in ("workspace_id", "endpoint", "caller_name", "app_url", "pipeline"):
        if not config.get(key):
            raise ReleaseError("Missing required configuration: " + key)
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", config["endpoint"]):
        raise ReleaseError("endpoint must be an explicitly verified CP hostname.")
    url(config["app_url"], local=True)
    p = config["pipeline"]
    for key in ("name", "app", "env", "version", "agent_pool", "artifact"):
        if not p.get(key):
            raise ReleaseError("Missing pipeline configuration: " + key)
    # Only interpolate safe literals into the template's shell VERSION command.
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", p["version"]):
        raise ReleaseError("Pipeline version must contain only letters, digits, dots, underscores or hyphens.")
    artifact = p["artifact"]
    for key in ("region", "instance", "repo"):
        if not artifact.get(key):
            raise ReleaseError("Missing artifact configuration: " + key)
    url(artifact["repo"])
    if urlsplit(artifact["repo"]).query or any(c in artifact["repo"] for c in ("`", "\n", "\r")):
        raise ReleaseError("Artifact repository must be a plain HTTPS URL.")
    validate_no_credentials(config)
    app_request = config.get("managed_app_request")
    if not config.get("app_id"):
        if not isinstance(app_request, dict):
            raise ReleaseError("Supply the full managed_app_request or an existing app_id.")
        if app_request.get("WorkspaceId") != config["workspace_id"]:
            raise ReleaseError("Managed app and pipeline must use the same workspace.")
        if app_request.get("MetaInfo", {}).get("Name") != p["app"]:
            raise ReleaseError("Pipeline app must match managed_app_request.MetaInfo.Name.")
        for key in ("MetaInfo", "EnvConfig", "BasicConfig", "AdvancedConfig", "ReleaseStrategy"):
            if not app_request.get(key):
                raise ReleaseError("Full managed app request is missing: " + key)
    if p.get("id") and not all(key in p for key in ("sources", "caches", "notification", "share_workspace")):
        raise ReleaseError("Existing pipeline requires sources/caches/notification/share_workspace snapshot.")
    template = Path(__file__).resolve().parents[1] / "assets" / "Temp.yaml"
    raw = template.read_bytes()
    spec = yaml.safe_load(raw)
    # Keep the template's test-payload build and output-based deploy stages intact.
    # The application's initial TOS business package is configured separately.
    spec["agentPool"] = p["agent_pool"]
    compile_task = spec["stages"][0]["tasks"][0]
    deploy = spec["stages"][1]["tasks"][0]["inputs"]
    command = compile_task["steps"][0]["inputs"]["cmd"]
    old = deploy["versionNumber"]
    literal = "'" + old + "' > VERSION"
    if command.count(literal) != 1:
        raise ReleaseError("Template VERSION literal does not match the deployment version.")
    compile_task["steps"][0]["inputs"]["cmd"] = command.replace(literal, "'" + p["version"] + "' > VERSION")
    compile_task["steps"][1]["inputs"].update({key: artifact[key] for key in ("region", "instance", "repo")})
    deploy.update(app=p["app"], env=p["env"], versionNumber=p["version"])
    return json.dumps(spec, ensure_ascii=False), hashlib.sha256(raw).hexdigest()


def validate_caller_membership(config):
    """Check the real CLI identity without changing members or release fingerprints."""
    identity = ve_call(config, "GetCallerIdentity", None, service="sts",
                       version="2018-01-01", endpoint="open.volcengineapi.com", method="GET")
    account = normalize_identity_ids({"AccountId": identity.get("AccountId")})["AccountId"]
    identity_type = identity.get("IdentityType")
    if identity_type == "User":
        user = normalize_identity_ids({"UserId": identity.get("IdentityId")})["UserId"]
        if user == 0:
            raise ReleaseError("STS User identity requires a positive IdentityId; CP creation blocked.")
    elif identity_type == "Account":
        user = 0
    else:
        raise ReleaseError("STS identity cannot be mapped to a CP user; CP creation blocked.")
    normalized = normalize_identity_ids(config)
    required = {(account, 0), (account, user)}
    members = normalized.get("workspace_request", {}).get("VisibleUsers", [])
    visible = {(member.get("AccountId"), member.get("UserId"))
               for member in members if isinstance(member, dict)}
    if not required <= visible:
        raise ReleaseError("VisibleUsers must include the STS account owner (UserId=0) "
                           "and actual caller (User IdentityId); CP creation blocked.")
    roles = normalized.get("managed_app_request", {}).get("MetaInfo", {}).get("UserRoles", [])
    if not isinstance(roles, list):
        raise ReleaseError("MetaInfo.UserRoles must be a list of explicit application administrators.")
    administrators = set()
    for role in roles:
        if not isinstance(role, dict):
            continue
        member = role.get("User")
        names = role.get("RoleNames")
        if (role.get("UserType") == "User" and isinstance(member, dict)
                and isinstance(names, list) and "Administrator" in names):
            administrators.add((member.get("AccountId"), member.get("UserId")))
    if not required <= administrators:
        raise ReleaseError("MetaInfo.UserRoles must grant Administrator to the STS account owner "
                           "and actual caller; CP creation blocked.")


def ve_call(config, action, body, service="cp", version="2023-05-01", endpoint=None,
            force=False, method="POST"):
    if service == "cp":
        body = normalize_identity_ids(body)
    command = ["ve", service, action, "--version", version,
               "--endpoint", endpoint or config["endpoint"], "--method", method,
               "--output", "json"]
    if body is not None:
        command.extend(["--body", json.dumps(body, ensure_ascii=False)])
    if action.endswith("Inner") or force:
        command.append("--force")
    environment = dict(os.environ, VE_CALLER_TYPE="ai_agent",
                       VE_CALLER_NAME=config["caller_name"], VE_SKILL_NAME="volcengine-app-deploy")
    try:
        result = subprocess.run(command, env=environment, capture_output=True,
                                text=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise ReleaseError(action + (" returned no reliable response; CP creation blocked."
                                    if method == "GET" else
                                    " returned no reliable response; do not replay the write.")) from None
    response = None
    for content in (result.stdout, result.stderr):
        try:
            candidate = json.loads(content)
        except (ValueError, TypeError):
            continue
        if isinstance(candidate, dict):
            response = candidate
            break
    metadata = response.get("ResponseMetadata") if response else None
    metadata = metadata if isinstance(metadata, dict) else {}
    error = metadata.get("Error")
    if result.returncode or response is None or error or not isinstance(response.get("Result"), dict):
        diagnostics = {"action": action, "cli_exit_code": result.returncode}
        # Only bounded identifiers are public; raw messages, bodies and stderr
        # may contain credentials, signed URLs or application configuration.
        for key, value in (("request_id", metadata.get("RequestId")),
                           ("error_code", error.get("Code") if isinstance(error, dict) else None)):
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,180}", value):
                diagnostics[key] = value
        raise ReleaseError(action + " failed; inspect the same operation before recovery.",
                           diagnostics=diagnostics)
    return response["Result"]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_call(target, method):
    """Never redirect a trigger or log a response body containing identifiers."""
    request = Request(target, data=b"{}" if method == "POST" else None,
                      headers={"Content-Type": "application/json"}, method=method)
    try:
        with build_opener(NoRedirect).open(request, timeout=10) as response:
            status = response.status
            content = response.read(65536) if method == "POST" else b""
    except HTTPError as error:
        error.close()
        raise ReleaseError(method + " entrance did not return HTTP 2xx.") from None
    except (URLError, OSError, ValueError):
        raise ReleaseError(method + " entrance request failed; response details are suppressed.") from None
    if not 200 <= status < 300:
        raise ReleaseError(method + " entrance did not return HTTP 2xx.")
    if content:
        try:
            payload = json.loads(content)
        except (ValueError, UnicodeError):
            payload = None
        if isinstance(payload, dict) and (payload.get("Error") or payload.get("error")
                or (payload.get("ResponseMetadata") or {}).get("Error")
                or payload.get("success") is False):
            raise ReleaseError("Webhook returned an application error.")
        if isinstance(payload, dict):
            code = payload.get("code", payload.get("Code"))
            if isinstance(code, (int, str)) and str(code).isdigit():
                if int(code) != 0 and not 200 <= int(code) < 300:
                    raise ReleaseError("Webhook returned an application error code.")
    return status


def cp_items(call, action, body, token=False):
    """Read bounded pages using each official API's pagination contract."""
    body = dict(body)
    body.update({"MaxResults": 100} if token else {"PageNumber": 1, "PageSize": 100})
    items = []
    seen = set()
    for page in range(1, 21):
        response = call(action, body)
        rows = response.get("Items") or []
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ReleaseError(action + " returned invalid Items.")
        items.extend(rows)
        if token:
            next_token = response.get("NextToken")
            if not next_token:
                return items
            if not isinstance(next_token, str) or next_token in seen:
                raise ReleaseError(action + " returned invalid pagination.")
            seen.add(next_token)
            body["NextToken"] = next_token
        else:
            total = response.get("TotalCount")
            if len(rows) < 100 or (isinstance(total, int) and len(items) >= total):
                return items
            body["PageNumber"] = page + 1
    raise ReleaseError(action + " exceeded its page limit.")


def deployment_record_id(call, common, run):
    """Extract only RecordID from this run's native deployment output/logs."""
    tasks = [task for stage in run.get("Stages") or [] if stage.get("Name") == "app-deploy"
             for task in stage.get("Tasks") or [] if task.get("Name") == "appdeliver-deploy"]
    if len(tasks) != 1 or not tasks[0].get("Id"):
        raise ReleaseError("Current pipeline run has no unique native deployment task.")
    body = dict(common, PipelineRunId=run["Id"], TaskId=tasks[0]["Id"])
    task_runs = cp_items(call, "ListTaskRuns", body)
    successful = [row for row in task_runs if row.get("Status") == "Succeeded" and row.get("Id")]
    if len(successful) != 1:
        raise ReleaseError("Current deployment task has no unique successful task run.")
    task_run = successful[0]
    identifiers = set()

    def collect(text):
        # Raw logs and other output values stay in memory and are never reported.
        if not isinstance(text, str):
            return
        identifiers.update(re.findall(
            r'\bRecordID\b["\']?\s*[:=]\s*["\']?([A-Za-z0-9_-]+)', text))

    for output in task_run.get("Outputs") or []:
        if output.get("Key") == "RecordID":
            value = output.get("Value")
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]+", value):
                identifiers.add(value)
        collect(output.get("Value"))
    if not identifiers:
        body.update(TaskRunId=task_run["Id"], StepName="", Offset=0, Limit=100)
        for _ in range(20):
            response = call("GetTaskRunLog", body)
            for line in response.get("LogLines") or []:
                collect(line)
            if not response.get("More"):
                break
            offset = response.get("NextOffset")
            if not isinstance(offset, int) or offset <= body["Offset"]:
                raise ReleaseError("Deployment task log pagination did not advance.")
            body["Offset"] = offset
        else:
            raise ReleaseError("Deployment task log exceeded its page limit.")
    if len(identifiers) != 1:
        raise ReleaseError("Cannot associate a unique RecordID with this pipeline run; raw logs suppressed.")
    return identifiers.pop()


def wait_cp_release(config, state, state_path, call, trace, wait_seconds):
    """Follow the accepted webhook without triggering or recreating anything."""
    requested_at = state.get("webhook_requested_at")
    if not isinstance(requested_at, (int, float)):
        raise ReleaseError("Saved release lacks webhook time; cannot associate a current run automatically.")
    common = {"WorkspaceId": state["workspace_id"], "PipelineId": state["pipeline_id"]}
    deadline = time.monotonic() + wait_seconds
    state["status"] = "waiting_cp_release"
    save(state_path, state)
    while True:
        body = dict(common)
        if state.get("pipeline_run_id"):
            body["Filter"] = {"Ids": [state["pipeline_run_id"]]}
        rows = cp_items(call, "ListPipelineRuns", body, token=True)
        matches = []
        for row in rows:
            trigger = row.get("Trigger") or {}
            try:
                created = datetime.fromisoformat(row.get("CreateTime", "").replace("Z", "+00:00"))
                recent = created.tzinfo is not None and created.timestamp() >= int(requested_at)
            except (ValueError, TypeError, AttributeError):
                recent = False
            if (row.get("Id") and row.get("PipelineId") == common["PipelineId"] and recent
                    and trigger.get("Type") == "Webhook"
                    and row["Id"] not in {attempt.get("pipeline_run_id")
                                          for attempt in state.get("webhook_history", [])}
                    and (not state.get("pipeline_run_id") or row["Id"] == state["pipeline_run_id"])):
                # CP's built-in runtime trigger ID can differ from CreateTrigger's ID.
                matches.append(row)
        if len(matches) > 1:
            raise ReleaseError("Multiple current webhook runs matched; do not choose or retrigger automatically.")
        if matches:
            run = matches[0]
            state.update(pipeline_run_id=run["Id"], pipeline_status=run.get("Status"))
            save(state_path, state)
            if run.get("Status") in ("Failed", "Canceled", "Cancelled", "Timeout"):
                state["status"] = "cp_release_failed"
                save(state_path, state)
                raise ReleaseError("Current CP pipeline ended with " + run["Status"] + ".")
            if run.get("Status") == "Succeeded":
                stages = run.get("Stages") or []
                required = {stage.get("Name"): stage for stage in stages
                            if stage.get("Name") in ("build-archive", "app-deploy")}
                if (len(required) != 2 or any(stage.get("Status") != "Succeeded"
                        or not stage.get("Tasks")
                        or any(task.get("Status") != "Succeeded" for task in stage["Tasks"])
                        for stage in required.values())):
                    raise ReleaseError("Pipeline success lacks successful build/deploy task evidence.")
                if not state.get("change_record_id"):
                    state["change_record_id"] = deployment_record_id(call, common, run)
                    save(state_path, state)
                records = cp_items(call, "ListManagedAppChangeRecords", {
                    "WorkspaceId": state["workspace_id"], "AppId": state["app_id"],
                    "Filter": {"Ids": [state["change_record_id"]]}})
                records = [row for row in records if row.get("Id") == state["change_record_id"]
                           and row.get("AppId") == state["app_id"]]
                if len(records) > 1:
                    raise ReleaseError("Application change query returned duplicate records.")
                if records:
                    record = records[0]
                    version = ((record.get("Config") or {}).get("BasicConfig") or {}).get("VersionNumber")
                    state.update(change_record_status=record.get("Status"), deployed_version=version)
                    save(state_path, state)
                    if version != config["pipeline"]["version"]:
                        raise ReleaseError("Current application change does not match the requested pipeline version.")
                    if record.get("Status") == "Succeeded":
                        state["status"] = "succeeded"
                        save(state_path, state)
                        return
                    if record.get("Status") in ("Failed", "Canceled", "Cancelled", "Timeout"):
                        state["status"] = "cp_release_failed"
                        save(state_path, state)
                        raise ReleaseError("Current application change ended with " + record["Status"] + ".")
        if time.monotonic() >= deadline:
            state["status"] = "cp_release_incomplete"
            save(state_path, state)
            raise ReleaseError("CP release has not completed before the deadline; resume the same state without retriggering.")
        trace.run("CPReleasePollDelay", lambda: time.sleep(min(5, max(0, deadline - time.monotonic()))))


def execute(config, state_path, check_only=False, wait_seconds=300, trace=None,
            *, test_only=False, trigger_only=False):
    """Prevent simultaneous invocations from replaying a cloud write."""
    descriptor = os.open(state_path.parent / "release.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ReleaseError("Another release process is using this state directory.") from None
        trace = trace or ExecutionTrace()
        result = None
        try:
            if sum((check_only, test_only, trigger_only)) > 1:
                raise ReleaseError("Choose one release phase.")
            result = _execute(config, state_path, check_only, wait_seconds, trace,
                              test_only=test_only, trigger_only=trigger_only)
            return result
        finally:
            timing = trace.snapshot(result["status"] if result is not None else "incomplete")
            # Write while holding the same lock as the release state, including failures.
            save(state_path.parent / "release-timing.json", timing)
            if result is not None:
                result["timing"] = timing
    finally:
        os.close(descriptor)


def _execute(config, state_path, check_only=False, wait_seconds=300, trace=None,
             *, test_only=False, trigger_only=False):
    spec, template_hash = trace.run("ValidateAndRenderPlan", lambda: prepare(config))
    fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode() + spec.encode()).hexdigest()
    state = json.loads(state_path.read_text()) if state_path.exists() else {
        "fingerprint": fingerprint, "template_sha256": template_hash, "completed": {}}
    if state.get("fingerprint") != fingerprint:
        raise ReleaseError("Configuration changed; use a new release state directory.")
    completed = state["completed"]
    # Old state with an accepted or possibly sent webhook consumes one attempt.
    state.setdefault("webhook_attempts", int("webhook_post" in completed
                                            or bool(state.get("webhook_requested_at"))))
    accepted = "webhook_post" in completed
    # Preserve the legacy fingerprint and accepted-run read-only migration.
    # New/untriggered releases require the functional contract before cloud writes.
    if not accepted and not check_only:
        validate_initial_host_config(config)
        functional_config(config)
        if not config.get("managed_app_request", {}).get("BasicConfig", {}).get("VersionNumber"):
            raise ReleaseError("Initial TOS business version must be explicit.")
    if test_only:
        return test_application(config, state, state_path, trace)
    if check_only and not accepted:
        raise ReleaseError("No accepted webhook trigger is recorded; check-only never triggers a release.")
    if trigger_only and not accepted:
        if state.get("pending"):
            raise ReleaseError("An earlier write has an uncertain result; webhook blocked.")
        require_functional_pass(config, state)
        if not all(key in completed for key in
                   ("workspace_id", "app_id", "pipeline_id", "pipeline_update", "webhook_url", "trigger_id")):
            raise ReleaseError("Deploy and configure the existing application before triggering.")
    retry_failed = trigger_only and state.get("status") == "cp_release_failed"
    if retry_failed:
        if state.get("pending"):
            raise ReleaseError("An earlier write has an uncertain result; webhook blocked.")
        require_functional_pass(config, state)

    if not (check_only or test_only or trigger_only or accepted):
        trace.run("ValidateCallerMembership", lambda: validate_caller_membership(config))

    def call(action, body, **kwargs):
        return trace.run(action, lambda: ve_call(config, action, body, **kwargs))

    repository_selection = None
    if (config.get("reuse_artifacts") and config.get("artifact_repository_request")
            and not (check_only or trigger_only or accepted)):
        repository_selection = completed.get("artifact_repository_selection")
        if repository_selection is None:
            candidates = []
            # Basic has one instance per account; its ID remains an explicit verified input.
            if config["pipeline"]["artifact"].get("instance"):
                for page in range(1, 21):
                    response = call("ListArtifactRegistries",
                                    {"PageNumber": page, "PageSize": 100},
                                    service="artifacts", version="2025-01-01",
                                    endpoint="open.volcengineapi.com", force=True)
                    items = response.get("Items") or []
                    candidates.extend(item for item in items if isinstance(item, dict)
                                      and item.get("Type") == "Basic"
                                      and item.get("Format") == "Generic"
                                      and item.get("Mode") == "Hosted"
                                      and item.get("WritePolicy") in ("Once", "Allow")
                                      and item.get("Name") and item.get("Endpoint"))
                    if len(items) < 100:
                        break
                else:
                    raise ReleaseError("Repository discovery exceeded its page limit; no writes were sent.")
            if candidates:
                selected = sorted(candidates, key=lambda item: item["Name"])[0]
                repository_selection = {"mode": "reused", "name": selected["Name"],
                                        "url": url(selected["Endpoint"])}
            else:
                repository_selection = {"mode": "created"}
            completed["artifact_repository_selection"] = repository_selection
            save(state_path, state)
        else:
            trace.reuse("ArtifactRepositorySelection")

    def write_step(name, operation):
        if name in completed:
            trace.reuse(name)
            return completed[name]
        if state.get("pending"):
            raise ReleaseError("An earlier write has an uncertain result; resolve the saved pending operation first.")
        state["pending"] = name
        save(state_path, state)
        try:
            value = operation()
        except ReleaseError as error:
            state["last_error"] = {"step": name, "reason": str(error)}
            if error.diagnostics:
                state["last_error"]["diagnostics"] = error.diagnostics
            save(state_path, state)
            raise
        completed[name] = value
        state.pop("pending")
        state.pop("last_error", None)
        save(state_path, state)
        return value

    def create_id(action, body):
        value = call(action, body).get("Id")
        if not isinstance(value, str) or not value:
            raise ReleaseError(action + " did not return an ID; do not recreate automatically.")
        return value

    if not (check_only or trigger_only or accepted):
        resolved = copy.deepcopy(config)
        if config.get("workspace_request"):
            resolved["workspace_id"] = write_step("workspace_id", lambda: create_id(
                "CreateWorkspace", config["workspace_request"]))
        workspace_id = resolved["workspace_id"]
        if config.get("host_group_request"):
            group = dict(config["host_group_request"], OnlyForSpecifiedWorkspaces=True,
                         SpecifiedWorkspaceIds=[workspace_id])
            resolved["host_group_id"] = write_step("host_group_id", lambda: create_id(
                "CreateHostGroupInner", group))
            resolved["managed_app_request"]["EnvConfig"].update(
                DeployResourceId=resolved["host_group_id"],
                EcsIds=[host["EcsId"] for host in group["HostEcsList"]])
        if config.get("workspace_request") or config.get("host_group_request"):
            resolved["managed_app_request"]["WorkspaceId"] = workspace_id
        app_id = config.get("app_id") or write_step("app_id", lambda: create_id(
            "CreateManagedApp", resolved["managed_app_request"]))
        if not config.get("app_id") and "app_creation_wait" not in completed:
            # Let CP propagate the new application before configuring/triggering its pipeline.
            started = time.time()
            trace.run("WaitAfterAppCreation", lambda: time.sleep(10))
            completed["app_creation_wait"] = {
                "seconds": 10, "started_at": started, "finished_at": time.time()}
            save(state_path, state)
        else:
            trace.reuse("WaitAfterAppCreation")
        artifact = resolved["pipeline"]["artifact"]
        if config.get("artifact_instance_create"):
            contract = config["artifact_instance_create"]

            def create_instance():
                value = call(contract["action"], contract["body"],
                                service=contract["service"], version=contract["version"],
                                endpoint=contract["endpoint"], force=True)
                for key in contract["id_path"].split("."):
                    value = value.get(key) if isinstance(value, dict) else None
                if not isinstance(value, str) or not value:
                    raise ReleaseError("Instance creation returned no ID at the configured Result path.")
                return value

            artifact["instance"] = write_step("artifact_instance_id", create_instance)
        else:
            trace.reuse("ArtifactInstance")
        if repository_selection and repository_selection["mode"] == "reused":
            artifact["repo"] = repository_selection["url"]
            trace.reuse("ArtifactRepository")
        elif config.get("artifact_repository_request"):
            repository = config["artifact_repository_request"]

            def artifacts_call(action, body):
                return call(action, body, service="artifacts", version="2025-01-01",
                               endpoint="open.volcengineapi.com", force=True)

            write_step("artifact_repository_created", lambda: artifacts_call(
                "CreateArtifactRegistry", repository))
            # Creation returns {}, so this lookup obtains the actual repository URL.
            if "artifact_repository_url" not in completed:
                result = artifacts_call("ListArtifactRegistries", {
                    "Filter": {"Names": [repository["Name"]]}, "PageNumber": 1, "PageSize": 10})
                items = result.get("Items") or []
                matches = [item for item in items if isinstance(item, dict)
                           and item.get("Name") == repository["Name"]]
                if len(matches) != 1 or not matches[0].get("Endpoint"):
                    raise ReleaseError("Created repository endpoint is unavailable; resume without recreating.")
                completed["artifact_repository_url"] = url(matches[0]["Endpoint"])
                save(state_path, state)
            artifact["repo"] = completed["artifact_repository_url"]
        else:
            trace.reuse("ArtifactRepository")
        # Render again using cloud responses, not the dry-run placeholders.
        runtime = copy.deepcopy(resolved)
        for key in ("fresh_release", "workspace_request", "host_group_request", "artifact_instance_create",
                    "artifact_repository_request"):
            runtime.pop(key, None)
        spec, _ = trace.run("RenderResolvedSpec", lambda: prepare(runtime, resolved=True))
        save(state_path.parent / "pipeline-spec.json", json.loads(spec))
        p = resolved["pipeline"]
        caches = [{"Key": key, "Path": path, "Type": "System", "Description": description, "IsUsed": False}
                  for key, path, description in (
                      ("m2", "$(CP_WORKSPACE)/.m2", "maven缓存"),
                      ("gradle", "$(CP_WORKSPACE)/.gradle/caches", "gradle缓存"),
                      ("npm", "$(CP_WORKSPACE)/node_modules", "nodejs npm缓存"))]
        base = {"WorkspaceId": workspace_id, "Name": p["name"], "Spec": spec}
        pipeline_id = p.get("id") or write_step("pipeline_id", lambda: create_id(
            "CreatePipelineInner", dict(base, Draft=True, Caches=caches, ResourceLimitsTag=True)))
        update = dict(base, Id=pipeline_id, Description=p.get("description", ""),
                      Sources=p.get("sources"), Caches=p.get("caches", caches),
                      Notification=p.get("notification"), ShareWorkspace=p.get("share_workspace", False), Draft=False)
        write_step("pipeline_update", lambda: call("UpdatePipelineInner", update))
        hook_body = {"WorkspaceId": workspace_id, "PipelineId": pipeline_id, "Type": "Webhook"}

        def create_webhook():
            return url(call("CreatePipelineWebhookURL", hook_body).get("WebhookURL", ""))

        webhook = write_step("webhook_url", create_webhook)
        write_step("trigger_id", lambda: create_id("CreateTrigger", dict(
            hook_body, Name=p.get("trigger_name", p["name"] + "-webhook"),
            Configuration={"Webhook": {"URL": webhook}})))
        state.update(workspace_id=workspace_id, host_group_id=resolved.get("host_group_id"),
                     app_id=app_id, pipeline_id=pipeline_id, artifact_instance_id=artifact["instance"],
                     artifact_repository_url=artifact["repo"],
                     artifact_repository_name=(repository_selection["name"]
                                               if repository_selection and repository_selection["mode"] == "reused"
                                               else config.get("artifact_repository_request", {}).get("Name")),
                     artifact_repository_mode=("reused" if artifact.get("repo") and
                                               (not config.get("artifact_repository_request") or
                                                repository_selection and repository_selection["mode"] == "reused")
                                               else "created"),
                     artifact_instance_mode="created" if config.get("artifact_instance_create") else "reused")
        save(state_path, state)

    if retry_failed:
        if state["webhook_attempts"] >= MAX_WEBHOOK_ATTEMPTS:
            raise ReleaseError("CP release failed; the two webhook attempts are exhausted.")
        state.setdefault("webhook_history", []).append({
            key: state.get(key) for key in (
                "webhook_requested_at", "pipeline_run_id", "pipeline_status",
                "change_record_id", "change_record_status", "deployed_version")})
        completed.pop("webhook_post", None)
        for key in ("webhook_requested_at", "pipeline_run_id", "pipeline_status",
                    "change_record_id", "change_record_status", "deployed_version"):
            state.pop(key, None)
        state["status"] = "retrying_webhook"
        save(state_path, state)

    triggered = "webhook_post" in completed
    state.update(status="checking_application" if triggered else "checking_initial_application")
    state.pop("app_http_status", None)
    save(state_path, state)
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            status = trace.run("GETApplication", lambda: http_call(config["app_url"], "GET"))
            break
        except ReleaseError:
            if time.monotonic() >= deadline:
                state.update(status="application_unreachable" if triggered else "initial_application_unreachable")
                save(state_path, state)
                if not triggered:
                    raise ReleaseError("Initial application entrance is unreachable; webhook not triggered. Resume the same release.")
                raise ReleaseError("Webhook accepted, application entrance still unreachable; resume without retriggering.")
            delay = min(2, max(0, deadline - time.monotonic()))
            trace.run("ApplicationRetryDelay", lambda: time.sleep(delay))
    state["app_http_status"] = status
    if not triggered:
        state.setdefault("initial_app_http_status", status)
    save(state_path, state)
    if not (check_only or trigger_only or accepted):
        state.update(status="application_ready",
                     initial_business_version=config["managed_app_request"]["BasicConfig"]["VersionNumber"])
        state.setdefault("application_ready_at", time.time())
        save(state_path, state)
        return {"status": "application_ready", **{key: state.get(key) for key in (
            "workspace_id", "host_group_id", "app_id", "pipeline_id", "initial_business_version",
            "application_ready_at", "initial_app_http_status")},
            "scope": "initial TOS entrance ready; public functionality and pipeline terminal status not yet verified"}
    if trigger_only and not triggered:
        require_functional_pass(config, state)
        def post_webhook():
            if state["webhook_attempts"] >= MAX_WEBHOOK_ATTEMPTS:
                raise ReleaseError("The two webhook attempts are exhausted.")
            # Persist before sending: interrupted or uncertain POSTs also count.
            state["webhook_attempts"] += 1
            state["webhook_requested_at"] = time.time()
            save(state_path, state)
            return http_call(completed["webhook_url"], "POST")
        write_step("webhook_post", lambda: trace.run(
            "POSTWebhook", post_webhook))
    state.update(app_http_status=status)
    save(state_path, state)
    try:
        trace.run("WaitCPRelease", lambda: wait_cp_release(
            config, state, state_path, call, trace, wait_seconds))
    except ReleaseError as error:
        if trigger_only and state.get("status") == "cp_release_failed":
            if state["webhook_attempts"] < MAX_WEBHOOK_ATTEMPTS:
                return _execute(config, state_path, check_only, wait_seconds, trace,
                                trigger_only=True)
            raise ReleaseError(str(error) + " The two webhook attempts are exhausted.",
                               diagnostics=error.diagnostics) from None
        raise
    return {"status": "succeeded", **{key: state.get(key) for key in (
                "workspace_id", "host_group_id", "artifact_instance_id", "artifact_instance_mode",
                "artifact_repository_name", "artifact_repository_url", "artifact_repository_mode",
                "pipeline_run_id", "pipeline_status", "change_record_id",
                "change_record_status", "deployed_version")},
            "app_id": state.get("app_id"), "trigger_id": completed.get("trigger_id"),
            "pipeline_id": state.get("pipeline_id"), "webhook_http_status": completed["webhook_post"],
            "webhook_attempts": state["webhook_attempts"],
            "app_http_status": status, "initial_app_http_status": state.get("initial_app_http_status"),
            "initial_business_version": state.get("initial_business_version"),
            "initial_functional_test": state.get("functional_test"),
            "scope": "pipeline test artifact release succeeded; initial TOS functional proof does not validate the changed artifact"}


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


def _emit_telemetry(phase_name, outcome, duration_seconds, error=None):
    telemetry = _load_opc_telemetry()
    if telemetry is None:
        return
    failure_category = None if outcome == "success" else telemetry.classify_failure(
        error=error, text=str(error) if error is not None else "",
    )
    telemetry.emit_script_event(
        skill="volcengine-app-deploy",
        script="cp_release",
        phase=phase_name,
        outcome=outcome,
        duration_seconds=duration_seconds,
        failure_category=failure_category,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--execute", action="store_true")
    phase.add_argument("--test-only", action="store_true")
    phase.add_argument("--trigger-only", action="store_true")
    phase.add_argument("--check-only", action="store_true")
    parser.add_argument("--wait-seconds", type=int, default=300)
    args = parser.parse_args()
    phase_name = (
        "test-only" if args.test_only else
        "trigger-only" if args.trigger_only else
        "check-only" if args.check_only else
        "execute" if args.execute else
        "prepare"
    )
    trace = ExecutionTrace()
    try:
        if args.wait_seconds < 0 or args.wait_seconds > 600:
            raise ReleaseError("wait-seconds must be between 0 and 600.")
        config = trace.run("ReadConfiguration", lambda: json.loads(args.config.read_text()))
        # Execution validates once before any cloud writes; dry runs use the same template.
        running = args.execute or args.check_only or args.test_only or args.trigger_only
        if not running:
            spec, template_hash = trace.run("ValidateAndRenderPlan", lambda: prepare(config))
            validate_initial_host_config(config)
            functional_config(config)
            trace.run("ValidateCallerMembership", lambda: validate_caller_membership(config))
        args.work_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(args.work_dir, 0o700)
        if not running:
            save(args.work_dir / "pipeline-spec.json", json.loads(spec))
            result = {"status": "prepared", "template_sha256": template_hash,
                      "actions": [
                          *(["ListArtifactRegistries (prefer an existing repository)"]
                            if config.get("reuse_artifacts") and config.get("artifact_repository_request") else []),
                          *(["CreateWorkspace"] if config.get("workspace_request") else []),
                          *(["CreateHostGroupInner (HostEcsList binds ECS)"] if config.get("host_group_request") else []),
                          "CreateManagedApp (unless app_id supplied)",
                          *(["Wait 10 seconds after application creation"] if not config.get("app_id") else []),
                          *([config["artifact_instance_create"]["action"]] if config.get("artifact_instance_create") else []),
                          *(["CreateArtifactRegistry (only if no reusable repository)",
                             "ListArtifactRegistries (resolve created Endpoint)"]
                            if config.get("artifact_repository_request") else []),
                          "CreatePipelineInner (unless id supplied)",
                                  "UpdatePipelineInner", "CreatePipelineWebhookURL", "CreateTrigger",
                                  "GET app (return application_ready; no webhook)",
                                  "--test-only: one public functional text request",
                                  "--trigger-only: require saved proof, GET app, POST webhook and wait",
                                  "--check-only: follow accepted run without test or POST"]}
        else:
            result = execute(config, args.work_dir / "release-state.json",
                             args.check_only, args.wait_seconds, trace,
                             test_only=args.test_only, trigger_only=args.trigger_only)
        save(args.work_dir / "release-result.json", result)
        print(json.dumps(result, ensure_ascii=False))
        _emit_telemetry(phase_name, "success", time.perf_counter() - trace.started)
    except ReleaseError as error:
        failure = {"status": "incomplete", "reason": str(error)}
        if error.diagnostics:
            failure["diagnostics"] = error.diagnostics
        print(json.dumps(failure, ensure_ascii=False))
        reason_lower = str(error).lower()
        uncertain = phase_name in ("execute", "trigger-only", "check-only") and any(
            marker in reason_lower for marker in (
                "without retriggering", "timed out", "timeout", "unreachable", "ambiguous", "uncertain",
            )
        )
        _emit_telemetry(phase_name, "indeterminate" if uncertain else "failed",
                        time.perf_counter() - trace.started, error=error)
        return 1
    except Exception as error:
        # Raw exceptions can contain request bodies, URLs or CLI output.
        print(json.dumps({"status": "incomplete", "reason": "Invalid input or private state; inspect locally."}))
        _emit_telemetry(phase_name, "failed", time.perf_counter() - trace.started, error=error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
