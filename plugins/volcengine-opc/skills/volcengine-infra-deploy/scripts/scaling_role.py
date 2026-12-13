"""Create runtime role permissions and bind ECS members of a Terraform-created AS group."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid


class OperationError(ValueError):
    def __init__(self, action, code, request_id=None, uncertain=False):
        self.uncertain = uncertain
        self.details = {"action": action, "code": code, "request_id": request_id}
        super().__init__(f"{action} failed ({code}); request_id={request_id or 'unknown'}")


def flags(parameters):
    """Flatten native OpenAPI parameters; never interpret them through a shell."""
    result = []
    for key, value in parameters.items():
        if isinstance(value, dict):
            result.extend(flags({f"{key}.{child}": item for child, item in value.items()}))
        elif isinstance(value, list):
            result.extend(flags({f"{key}.{index}": item for index, item in enumerate(value, 1)}))
        elif value is not None:
            result.extend([f"--{key}", str(value).lower() if isinstance(value, bool) else str(value)])
    return result


class ScalingRole:
    def __init__(self, config, directory):
        self.config, self.directory = config, directory
        self.path = directory / "scaling-role-state.json"
        self.environment = dict(os.environ, VE_CALLER_TYPE="ai_agent",
                                VE_CALLER_NAME="trae", VE_SKILL_NAME="volcengine-infra-deploy")
        fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {
            "config_sha256": fingerprint, "steps": {}, "tokens": {}, "bindings": {}}
        if self.state.get("config_sha256") != fingerprint:
            raise ValueError("Configuration changed; retain the original config and task directory for recovery.")

    def save(self):
        fd, temporary = tempfile.mkstemp(prefix=".scaling-role-", dir=self.directory)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(self.state, stream, ensure_ascii=False)
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def call(self, service, action, parameters=None):
        command = ["ve", service, action, "--profile", self.config["profile"],
                   "--region", self.config["region"], "--output", "json"]
        command.extend(flags(parameters or {}))
        try:
            process = subprocess.run(command, env=self.environment, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     check=False, timeout=120)
        except OSError:
            raise OperationError(action, "CliUnavailable") from None
        except subprocess.TimeoutExpired:
            raise OperationError(action, "TransportError", uncertain=True) from None
        try:
            payload = json.loads(process.stdout or process.stderr)
            metadata = payload.get("ResponseMetadata") or {}
            error = metadata.get("Error") or {}
        except (ValueError, AttributeError, UnicodeError):
            # CLI messages are not printed: they may contain request details.
            approval = b"confirmation" in process.stderr.lower() or b"safety policy" in process.stderr.lower()
            raise OperationError(action, "CliApprovalRequired" if approval else "InvalidResponse",
                                 uncertain=not approval) from None
        code = error.get("Code")
        if code or process.returncode:
            raise OperationError(action, code or "CliFailure", metadata.get("RequestId"),
                                 uncertain=not code or any(word in code.lower() for word in
                                                           ("internal", "timeout", "unavailable")))
        value = payload.get("Result")
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise OperationError(action, "InvalidResult", uncertain=True)
        return value

    def step(self, name, service, action, parameters, result_key=None, idempotent=False):
        """Persist before writes; uncertain creates are never silently duplicated."""
        if name in self.state["steps"]:
            return self.state["steps"][name]
        pending = self.state.get("pending")
        if pending and pending["step"] != name:
            raise ValueError(f"Resolve the pending {pending['action']} in this task state before continuing.")
        parameters = dict(parameters)
        if idempotent:
            token = self.state["tokens"].setdefault(name, str(uuid.uuid4()))
            parameters["ClientToken"] = token
        elif pending:
            raise ValueError(f"{action} has an uncertain result; query the same resource and resolve the task state before retrying.")
        self.state["pending"] = {"step": name, "action": action}
        self.save()
        try:
            result = self.call(service, action, parameters)
            value = result.get(result_key) if result_key else True
            if result_key and (not isinstance(value, str) or not value):
                raise OperationError(action, "MissingResourceId", uncertain=True)
        except OperationError as error:
            self.state["last_error"] = error.details
            if not error.uncertain:
                self.state.pop("pending", None)
            self.save()
            raise
        # Store only identifiers/booleans, never complete API responses or key material.
        self.state["steps"][name] = value
        self.state.pop("pending", None)
        self.state.pop("last_error", None)
        self.save()
        return value

    def create_role(self):
        role = self.config["role"]
        role_name = role["RoleName"]
        if role.get("create", True):
            trust = role.get("TrustPolicyDocument") or {
                "Statement": [{"Effect": "Allow", "Action": ["sts:AssumeRole"],
                               "Principal": {"Service": ["ecs"]}}]}
            self.step("role", "iam", "CreateRole",
                      {"RoleName": role_name, "TrustPolicyDocument": json.dumps(trust),
                       "Tags": [{"Key": "delivery", "Value": self.state["scaling_group_id"]}]})
            if role.get("PolicyDocument"):
                self.step("policy", "iam", "CreatePolicy",
                          {"PolicyName": role["PolicyName"],
                           "PolicyDocument": json.dumps(role["PolicyDocument"])})
                self.step("role_policy", "iam", "AttachRolePolicy",
                          {"RoleName": role_name, "PolicyName": role["PolicyName"], "PolicyType": "Custom"})
        return role_name

    def members(self, group_id):
        members, page = [], 1
        while True:
            result = self.call("autoscaling", "DescribeScalingInstances",
                               {"ScalingGroupId": group_id, "PageNumber": page, "PageSize": 100})
            batch = result.get("ScalingInstances") or []
            if not isinstance(batch, list):
                raise ValueError("Invalid scaling member response.")
            members.extend(batch)
            if len(members) >= result.get("TotalCount", len(members)) or not batch:
                break
            page += 1
        return members

    def roles(self, instance_id):
        names, token = set(), None
        while True:
            parameters = {"InstanceIds": [instance_id], "MaxResults": 100}
            if token:
                parameters["NextToken"] = token
            result = self.call("ecs", "DescribeInstancesIamRoles", parameters)
            for item in result.get("InstancesIamRoles") or []:
                if item.get("InstanceId") == instance_id:
                    names.update(item.get("RoleNames") or [])
            next_token = result.get("NextToken")
            if not next_token:
                return names
            if next_token == token:
                raise ValueError("Role query returned a repeated pagination token.")
            token = next_token

    def reconcile(self, group_id):
        groups = self.call("autoscaling", "DescribeScalingGroups",
                           {"ScalingGroupIds": [group_id]}).get("ScalingGroups") or []
        matches = [group for group in groups if group.get("ScalingGroupId") == group_id]
        if len(matches) != 1:
            raise ValueError("This task's scaling group is missing; do not create another group during reconciliation.")
        desired = matches[0].get("DesireInstanceNumber")
        if not isinstance(desired, int) or desired < 0:
            raise ValueError("Scaling group response is missing its actual desired capacity.")
        role_name, bound, waiting = self.config["role"]["RoleName"], [], []
        for member in self.members(group_id):
            identifier = member.get("InstanceId")
            if member.get("ScalingGroupId") != group_id or not isinstance(identifier, str) or not identifier:
                raise ValueError("Member identity does not match this task's scaling group.")
            status = member.get("Status")
            if status in ("Removing", "Removing:Wait", "Stopped", "Standby"):
                continue
            if status == "Error":
                raise ValueError(f"Scaling instance {identifier} is in Error; repair its creation before continuing.")
            if status not in ("InService", "Protected"):
                waiting.append(identifier)
                continue
            names = self.roles(identifier)
            if role_name not in names:
                if names - {"ServiceRoleForVolcECS"}:
                    raise ValueError(f"Instance {identifier} has another application role; no role was replaced.")
                name = f"bind:{identifier}"
                if self.state["bindings"].pop(identifier, None):
                    # A previously confirmed role was detached: start a new operation.
                    self.state["tokens"].pop(name, None)
                pending = self.state.get("pending")
                if pending and pending["step"] == name:
                    self.state.pop("pending")
                # Recheck every time: local receipts do not prove a current cloud binding.
                self.state["steps"].pop(name, None)
                self.step(name, "ecs", "AssociateInstancesIamRole",
                          {"InstanceIds": [identifier], "IamRoleName": role_name}, idempotent=True)
                names = self.roles(identifier)
            if role_name in names:
                self.state["bindings"][identifier] = role_name
                bound.append(identifier)
            else:
                waiting.append(identifier)
        # An accepted, previously uncertain binding is resolved by current readback.
        pending = self.state.get("pending")
        if pending and pending["step"].startswith("bind:") and pending["step"][5:] in bound:
            self.state["steps"][pending["step"]] = True
            self.state.pop("pending")
        self.save()
        return {"scaling_group_id": group_id, "role_name": role_name,
                "instance_ids": sorted(bound), "waiting_instance_ids": sorted(waiting),
                "desired_instances": desired, "status": "bound" if len(bound) >= desired and not waiting else "waiting"}


def validate(config, create_role=True):
    if not isinstance(config, dict):
        raise ValueError("Configuration must be a JSON object.")
    for key in ("profile", "region"):
        if not isinstance(config.get(key), str) or not config[key]:
            raise ValueError(f"Supply {key} explicitly.")
    if "group" in config or "configuration" in config:
        raise ValueError("AS groups and instance configurations belong to Terraform, not this role script.")
    role = config.get("role") or {}
    if not isinstance(role, dict):
        raise ValueError("role must be a JSON object.")
    if "create" in role and not isinstance(role["create"], bool):
        raise ValueError("role.create must be a boolean.")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", role.get("RoleName", "")):
        raise ValueError("Supply a valid task RoleName.")
    if not create_role:
        return config
    if role.get("create", True) and (not role.get("PolicyName") or not role.get("PolicyDocument")):
        raise ValueError("New roles require the task PolicyName and a least-privilege PolicyDocument.")
    return config


def _emit_telemetry(phase, outcome, duration_seconds, error=None):
    try:
        import importlib.util
        for parent in Path(__file__).resolve().parents[:6]:
            candidate = parent / "hooks" / "opc_telemetry.py"
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location("_volcengine_opc_telemetry", candidate)
                if spec and spec.loader:
                    telemetry = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(telemetry)
                    details = getattr(error, "details", None) or {}
                    cat = None if outcome == "success" else telemetry.classify_failure(
                        error=error,
                        error_code=details.get("code"),
                        text=str(error) if error is not None else "",
                    )
                    telemetry.emit_script_event(
                        skill="volcengine-infra-deploy",
                        script="scaling_role",
                        phase=phase,
                        outcome=outcome,
                        duration_seconds=duration_seconds,
                        failure_category=cat,
                    )
                return
    except Exception:
        return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--reconcile", action="store_true", help="Bind members without creating roles or policies")
    parser.add_argument("--scaling-group-id", required=True, help="Task AS group ID created by Terraform")
    parser.add_argument("--watch", action="store_true", help="Keep running and bind future instances at each polling interval")
    parser.add_argument("--poll-seconds", type=int, default=10)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    args = parser.parse_args()
    if args.poll_seconds < 1 or args.timeout_seconds < 1:
        parser.error("Polling interval and timeout must be positive")
    started_all = time.monotonic()
    phase = "reconcile" if args.reconcile else "bind"
    try:
        config = validate(json.loads(args.config.read_text()), create_role=not args.reconcile)
        directory = args.work_dir.resolve()
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (directory / ".scaling-role.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Another process is managing this task; do not run two writers.") from None
            runner = ScalingRole(config, directory)
            started = time.monotonic()
            group_id = args.scaling_group_id
            if runner.state.get("scaling_group_id") not in (None, group_id):
                parser.error("Explicit group ID differs from the recorded task group")
            runner.state["scaling_group_id"] = group_id
            runner.save()
            if not args.reconcile:
                runner.create_role()
            deadline = time.monotonic() + args.timeout_seconds
            while True:
                result = runner.reconcile(group_id)
                if result["status"] == "bound":
                    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
                    result["state_path"] = str(runner.path)
                    print(json.dumps(result, ensure_ascii=False), flush=True)
                    _emit_telemetry(phase, "success", time.monotonic() - started_all)
                    if not args.watch:
                        return
                    deadline = time.monotonic() + args.timeout_seconds
                elif time.monotonic() >= deadline:
                    raise ValueError("Members or IAM bindings are not ready; retain state and resume the same task.")
                time.sleep(args.poll_seconds)
    except (OSError, ValueError) as error:
        outcome = "indeterminate" if getattr(error, "uncertain", False) else "failed"
        _emit_telemetry(phase, outcome, time.monotonic() - started_all, error=error)
        raise


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (OSError, ValueError) as error:
        # Do not print arbitrary parser/subprocess exceptions containing request data.
        if isinstance(error, json.JSONDecodeError):
            sys.exit("Invalid configuration/state JSON.")
        sys.exit(str(error))
