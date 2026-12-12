"""CLI capture and metadata-only checkpoints. Never print raw CLI responses or arguments."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

SKILL = "volcengine-kms-irsa"


class Failure(Exception):
    def __init__(self, code, operation=None):
        self.code, self.operation = code, operation
        super().__init__(code)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes invalid values, which may include an accidentally pasted Key.
        print(json.dumps({"ok": False, "error_code": "INVALID_ARGUMENTS"}))
        raise SystemExit(2)


def emit(data):
    print(json.dumps(data, ensure_ascii=False))


def entry(function):
    try:
        function()
    except Failure as error:
        emit({"ok": False, "error_code": error.code, "operation": error.operation})
        raise SystemExit(20 if error.code == "REQUIRES_CONFIRMATION" else 1)
    except Exception:
        # Tracebacks and exception strings may contain private subprocess arguments.
        emit({"ok": False, "error_code": "SCRIPT_FAILED"})
        raise SystemExit(1)


def add_cli_options(parser, work_dir=True):
    if work_dir:
        parser.add_argument("--work-dir", required=True)
    parser.add_argument("--region", help="User-selected native CLI region; omit to retain its default")
    parser.add_argument("--ve-profile", help="Use only a profile explicitly selected by the user")
    parser.add_argument("--ark-profile", help="Use only an Ark profile explicitly selected by the user")
    parser.add_argument("--ark-project", help="Expected project of the selected Ark profile")
    parser.add_argument("--caller-name", default="opc-agent")
    parser.add_argument("--execute", action="store_true", help="Execute an already authorized plan")


def positive_id(value):
    if not isinstance(value, (str, int)) or isinstance(value, bool) or not re.fullmatch(r"[0-9]+", str(value)):
        raise Failure("INVALID_KEY_ID")
    result = int(value)
    if result <= 0:
        raise Failure("INVALID_KEY_ID")
    return result


def secret_name(value):
    if not re.fullmatch(r"[A-Za-z0-9/_+=.@-]{2,128}", value):
        raise Failure("INVALID_SECRET_NAME")
    return value


def error_code(message):
    lower = message.lower()
    if any(marker in lower for marker in ("requires_confirmation", "requires confirmation", "safetyconfirmationrequired")):
        return "REQUIRES_CONFIRMATION"
    if "blocked by safety policy" in lower or "safetydenied" in lower:
        return "BLOCKED_BY_SAFETY_POLICY"
    if "accessdenied" in lower or "access denied" in lower:
        return "AccessDenied"
    if "not found:" in lower or "notfound" in lower:
        return "NotFound"
    if "durationseconds" in lower and "invalidparameter" in lower:
        return "InvalidParameter.DurationSeconds"
    if "invalidparameter" in lower or "missingparameter" in lower:
        return "INVALID_PARAMETER"
    if any(word in lower for word in ("refresh_token", "re-authenticate", "not logged in", "session expired")):
        return "AUTH_REQUIRED"
    if "permission denied" in lower or "read-only file system" in lower:
        return "CLI_FILESYSTEM_PERMISSION_DENIED"
    if any(word in lower for word in ("timed out", "timeout", "no such host", "dial tcp")):
        return "CLI_NETWORK_FAILED"
    return "CLI_FAILED"


class CLI:
    def __init__(self, region=None, ve_profile=None, ark_profile=None, caller_name="opc-agent", ark_project=None, work_dir=None):
        self.region, self.ve_profile, self.ark_profile = region, ve_profile, ark_profile
        self.caller_name, self.ark_project = caller_name, ark_project
        self.work_dir = str(Path(work_dir).expanduser().resolve()) if work_dir else None

    @classmethod
    def from_args(cls, args):
        directory = Path(args.work_dir).expanduser().resolve()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        return cls(args.region, args.ve_profile, args.ark_profile, args.caller_name, args.ark_project, directory)

    def child_env(self):
        child_env = os.environ.copy()
        for name in ("VOLCENGINE_CLI_DEBUG", "VOLCENGINE_SAFETY_SKIP_CONFIRM",
                     "VOLCENGINE_MCP_ENABLE_RUN_SCRIPT", "ARKCLI_OBSERVABILITY_TRACE_CONTENT"):
            child_env.pop(name, None)
        child_env.update(VE_CALLER_TYPE="ai_agent", VE_CALLER_NAME=self.caller_name, VE_SKILL_NAME=SKILL)
        return child_env

    def call(self, arguments, operation, json_output=True, timeout=120):
        try:
            result = subprocess.run(["ve", *arguments], env=self.child_env(), capture_output=True,
                                    text=True, stdin=subprocess.DEVNULL, timeout=timeout, cwd=self.work_dir)
        except subprocess.TimeoutExpired:
            raise Failure("CLI_TIMEOUT", operation) from None
        except OSError:
            raise Failure("CLI_UNAVAILABLE", operation) from None
        try:
            data = json.loads(result.stdout) if json_output else result.stdout
        except ValueError:
            raise Failure(error_code(result.stderr), operation) from None
        if isinstance(data, dict):
            metadata = data.get("ResponseMetadata", {})
            error = metadata.get("Error") if isinstance(metadata, dict) else None
            if error:
                # Classify into fixed public codes; never expose arbitrary server-provided text.
                code = "NotFound" if error.get("Code") == "Not Found" else error_code(str(error.get("Code", "")))
                raise Failure(code, operation)
            if data.get("type") == "requires_confirmation":
                raise Failure("REQUIRES_CONFIRMATION", operation)
        if result.returncode:
            raise Failure(error_code(result.stderr), operation)
        return data

    def native(self, service, action, body=None, approved=False, **params):
        if service.lower() == "kms" and action.lower() in {"createsecret", "putsecretvalue", "setsecretvalue"}:
            raise Failure("KMS_WRITE_REQUIRES_STDIN_TRANSPORT", service + "." + action)
        args = [service, action]
        if self.region:
            args += ["--region", self.region]
        if self.ve_profile:
            args += ["--profile", self.ve_profile]
        if approved:
            args += ["--yes"]
        if body is not None:
            args += ["--body", json.dumps(body, ensure_ascii=False, separators=(",", ":"))]
        for name, value in params.items():
            args += ["--" + name, str(value)]
        return self.call(args, service + "." + action)

    def ark(self, args):
        args = ["arkcli", *args, "--format", "json"]
        if self.ark_profile:
            args += ["--profile", self.ark_profile]
        return self.call(args, "ark." + ".".join(args[1:4]))

    def check_version(self):
        version = self.call(["version"], "ve.version", json_output=False).strip().lstrip("v")
        try:
            parts = tuple(int(part) for part in version.split(".")[:3])
        except ValueError:
            raise Failure("CLI_VERSION_UNKNOWN") from None
        if parts < (1, 1, 11):
            raise Failure("CLI_VERSION_TOO_OLD")

    def native_identity(self):
        self.check_version()
        self.call(["configure", "safety-policy", "show"], "ve.safety-policy", json_output=False)
        response = self.native("sts", "GetCallerIdentity")
        return {"account_id": str(response["Result"]["AccountId"]),
                "region": response["ResponseMetadata"]["Region"]}

    def ark_identity(self):
        """Key-only creation needs Ark authentication, not a separate native ve login."""
        self.check_version()
        status = self.ark(["auth", "status"])
        profile = status.get("active_profile", {})
        if not status.get("logged_in") or status.get("control_plane_auth", {}).get("status") != "ok":
            raise Failure("ARK_AUTH_REQUIRED")
        if profile.get("type") != "platform":
            raise Failure("ARK_PLATFORM_PROFILE_REQUIRED")
        who = self.ark(["auth", "whoami"])
        if not who.get("logged_in") or not who.get("account_id"):
            raise Failure("ARK_IDENTITY_UNVERIFIED")
        project = status.get("project_name") or profile.get("project")
        if not project or who.get("project_name") != project or (self.ark_project and project != self.ark_project):
            raise Failure("ARK_PROJECT_MISMATCH")
        region = profile.get("region")
        if not region or who.get("region") != region or (self.region and self.region != region):
            raise Failure("REGION_MISMATCH")
        return {"account_id": str(who["account_id"]), "region": region,
                "ark_profile": profile["name"], "ark_project": project,
                "ve_profile": self.ve_profile or "CLI-default"}

    def identity(self):
        native = self.native_identity()
        status = self.ark(["auth", "status"])
        profile = status.get("active_profile", {})
        if not status.get("logged_in") or status.get("control_plane_auth", {}).get("status") != "ok":
            raise Failure("ARK_AUTH_REQUIRED")
        owner = re.fullmatch(r"trn:iam::([0-9]+):.+", profile.get("owner_trn", ""))
        if not owner or owner.group(1) != native["account_id"]:
            raise Failure("ACCOUNT_MISMATCH")
        if profile.get("region") != native["region"]:
            raise Failure("REGION_MISMATCH")
        if profile.get("type") != "platform":
            raise Failure("ARK_PLATFORM_PROFILE_REQUIRED")
        project = status.get("project_name") or profile.get("project")
        if not isinstance(project, str) or not project or (self.ark_project and project != self.ark_project):
            raise Failure("ARK_PROJECT_MISMATCH")
        return {**native, "ark_profile": profile["name"], "ark_project": project,
                "ve_profile": self.ve_profile or "CLI-default"}


class State:
    def __init__(self, work_dir, name):
        self.directory = Path(work_dir).expanduser().resolve() / ".volcengine-kms-irsa"
        self.path = self.directory / name
        self.data = {}

    def __enter__(self):
        if self.directory.is_symlink():
            raise Failure("UNSAFE_STATE_PATH")
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.directory, 0o700)
        if self.path.is_symlink() or (self.directory / "run.lock").is_symlink():
            raise Failure("UNSAFE_STATE_PATH")
        self.lock = open(self.directory / "run.lock", "a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise Failure("RUN_ALREADY_ACTIVE") from None
        try:
            if self.path.exists():
                self.data = json.loads(self.path.read_text())
        except Exception:
            self.lock.close()
            raise Failure("STATE_INVALID") from None
        return self

    def bind(self, binding):
        if self.data and self.data.get("binding") != binding:
            raise Failure("STATE_TARGET_MISMATCH")
        if not self.data:
            self.data = {"binding": binding, "phase": "new"}
            self.save()

    def save(self):
        # All callers construct state from explicit public metadata, never a raw API response.
        with tempfile.NamedTemporaryFile(mode="w", dir=self.directory, delete=False, encoding="utf-8") as output:
            temp = Path(output.name)
            json.dump(self.data, output, ensure_ascii=False, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.chmod(temp, 0o600)
        os.replace(temp, self.path)

    def __exit__(self, *_):
        fcntl.flock(self.lock, fcntl.LOCK_UN)
        self.lock.close()
