"""Apply resources and upload the artifact, or upload only using existing outputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time


def refresh_identity(profile, environment):
    """Let the official SDK refresh its private cache; return no credential values."""
    helper = Path(__file__).resolve().parent / "identity-refresh"
    sdk_environment = dict(environment, GOWORK="off", GOFLAGS="-mod=readonly")
    started = time.perf_counter()
    try:
        result = subprocess.run(
            ["go", "run", ".", "--profile", profile], cwd=helper,
            env=sdk_environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("Official SDK identity refresh could not run; check Go >= 1.20 and CLI login.") from None
    if result.returncode:
        raise ValueError("Official SDK identity refresh failed; check Go dependencies and restore the selected CLI login.")
    try:
        identity = json.loads(result.stdout)
        if (not isinstance(identity, dict) or identity.get("status") != "ready"
                or identity.get("profile") != profile
                or not all(isinstance(identity.get(key), bool) for key in ("refreshed", "persisted"))):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("Official SDK returned an invalid identity refresh result.") from None
    # Only the explicit safe fields may enter the public execution summary.
    safe = {key: identity[key] for key in ("status", "profile", "refreshed", "persisted")}
    return safe, round(time.perf_counter() - started, 3)


def run(directory, log_dir, environment, *arguments, log_name=None):
    # Terraform diagnostics can contain secrets; keep full output in private files.
    log_path = log_dir / f"{log_name or arguments[0]}.log"
    started = time.perf_counter()
    with log_path.open("wb") as log:
        result = subprocess.run(
            ["terraform", *arguments], cwd=directory,
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            check=False, env=environment,
        )
    if result.returncode:
        raise ValueError(
            f"terraform {arguments[0]} failed (exit {result.returncode}); "
            f"inspect and redact {log_path} locally before sharing"
        )
    return round(time.perf_counter() - started, 3)


def read_terraform_json(directory, environment, *arguments, input_text=None):
    """Read structured state/output without exposing its possibly sensitive content."""
    result = subprocess.run(
        ["terraform", *arguments], cwd=directory, env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        check=False,
        **({"input": input_text.encode()} if input_text is not None
           else {"stdin": subprocess.DEVNULL}),
    )
    try:
        if result.returncode:
            raise ValueError
        return json.loads(result.stdout)
    except (ValueError, UnicodeError):
        raise ValueError("Could not read Terraform state/output; repair the same working directory.") from None


def prepare_security_group(directory, log_dir, environment, profile, address, variables, parallelism):
    """Create without business rules, then wait and query before any rule update."""
    def group_id():
        state = read_terraform_json(directory, environment, "show", "-json")
        modules = [state.get("values", {}).get("root_module", {})]
        while modules:
            module = modules.pop()
            modules.extend(module.get("child_modules", []))
            for resource in module.get("resources", []):
                if resource.get("address") == address:
                    return resource.get("values", {}).get("security_group_id")
        return None

    started = time.perf_counter()
    identifier = group_id()
    create_seconds = 0
    if not identifier:
        create_seconds = run(
            directory, log_dir, environment, "apply", "-input=false", "-auto-approve",
            "-no-color", f"-parallelism={parallelism}", f"-target={address}",
            *variables, "-var=security_group_rules_ready=false", log_name="security-group-create",
        )
        identifier = group_id()
    if not isinstance(identifier, str) or not identifier:
        raise ValueError("Security group ID is missing; inspect the same task state before resuming.")
    # A targeted apply may omit root outputs. Evaluate the selected input instead.
    region = read_terraform_json(
        directory, environment, "console", "-no-color", *variables, input_text="var.region\n")
    if not isinstance(region, str) or not region:
        raise ValueError("Security group readiness query requires a valid region variable.")
    time.sleep(10)
    query_environment = dict(environment, VE_CALLER_TYPE="ai_agent",
                             VE_CALLER_NAME="trae", VE_SKILL_NAME="volcengine-infra-deploy")
    result = subprocess.run(
        ["ve", "vpc", "DescribeSecurityGroups", "--profile", profile, "--region", region,
         "--SecurityGroupIds.1", identifier, "--output", "json"],
        env=query_environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, check=False, timeout=60,
    )
    try:
        payload = json.loads(result.stdout)
        groups = payload.get("Result", {}).get("SecurityGroups") or []
        matches = [group for group in groups if group.get("SecurityGroupId") == identifier]
        ready = (result.returncode == 0 and not payload.get("ResponseMetadata", {}).get("Error")
                 and len(matches) == 1 and matches[0].get("Status") == "Available")
    except (ValueError, UnicodeError, AttributeError, TypeError):
        ready = False
    if not ready:
        raise ValueError("Security group is not confirmed Available after 10 seconds; retain state and retry. Rules were not updated.")
    return {"id": identifier, "status": "Available", "wait_seconds": 10,
            "create_seconds": create_seconds,
            "total_seconds": round(time.perf_counter() - started, 3)}


def upload_artifact(directory, environment, profile, artifact, key=None):
    """Upload the binary package using existing outputs and the authorized CLI identity."""
    outputs = {}
    for name in ("tos_bucket", "tos_endpoint", "region"):
        result = subprocess.run(
            ["terraform", "output", "-json", name], cwd=directory, env=environment,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=False,
        )
        try:
            value = json.loads(result.stdout)
        except (ValueError, UnicodeError):
            value = None
        if result.returncode or not isinstance(value, str) or not value:
            raise ValueError(f"Artifact upload needs existing Terraform output {name}. Resume the same state.")
        outputs[name] = value
    digest = hashlib.sha256()
    with artifact.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    target = {"bucket": outputs["tos_bucket"], "region": outputs["region"],
              "endpoint": outputs["tos_endpoint"], "sha256": digest.hexdigest(),
              "key": key or f"artifacts/{digest.hexdigest()}/{artifact.name}"}
    receipt = directory / "artifact-upload.json"
    if receipt.exists():
        previous = json.loads(receipt.read_text())
        if isinstance(previous, dict) and all(previous.get(name) == value for name, value in target.items()):
            return {"status": "reused", **target}
    try:
        import tos
        from tos.credential import Credentials, CredentialsProvider
        from volcenginesdkcore.auth.providers.cli_config_provider import CLIConfigCredentialProvider
    except ImportError:
        raise ValueError("Install scripts/requirements.txt with this interpreter and resume artifact upload.") from None

    # Adapt the official CLI provider without exporting credentials to argv or files.
    cli = CLIConfigCredentialProvider(profile_name=profile)

    class UploadCredentials(CredentialsProvider):
        def get_credentials(self):
            value = cli.get_credentials()
            return Credentials(value.ak, value.sk, value.session_token)

    client = None
    try:
        client = tos.TosClientV2(endpoint=target["endpoint"], region=target["region"],
                                 credentials_provider=UploadCredentials())
        result = client.put_object_from_file(
            target["bucket"], target["key"], str(artifact),
            acl=tos.ACLType.ACL_Private, content_type="application/octet-stream",
        )
        if not 200 <= result.status_code < 300:
            raise ValueError
    except Exception:
        # SDK errors may contain request data. Never print the raw exception.
        raise ValueError("Private TOS artifact upload failed. Repair and resume the same state.") from None
    finally:
        if client is not None:
            client.close()
    # A successful upload is recorded only after the SDK has checked the response.
    fd, temporary = tempfile.mkstemp(dir=directory, prefix=".artifact-upload-")
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(target, stream)
        os.replace(temporary, receipt)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {"status": "uploaded", **target}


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


def _emit_telemetry(phase, outcome, duration_seconds, error=None, metrics=None):
    telemetry = _load_opc_telemetry()
    if telemetry is None:
        return
    failure_category = None if outcome == "success" else telemetry.classify_failure(
        error=error, text=str(error) if error is not None else "",
    )
    telemetry.emit_script_event(
        skill="volcengine-infra-deploy",
        script="terraform_apply",
        phase=phase,
        outcome=outcome,
        duration_seconds=duration_seconds,
        failure_category=failure_category,
        metrics=metrics,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--template", choices=["ecs-mysql-eip-as"],
                        help="Copy the packaged example into a new directory before deployment")
    parser.add_argument("--security-group-resource", default="volcenginecc_vpc_security_group.app",
                        help="Security group address for templates declaring security_group_rules_ready")
    parser.add_argument("--output-parent", required=True, type=Path)
    parser.add_argument("--profile", required=True,
                        help="Authorized CLI profile, also used as Terraform's profile variable")
    parser.add_argument("--var-file", type=Path, action="append", default=[])
    parser.add_argument("--plugin-cache-dir", type=Path,
                        help="Reuse provider downloads in a persistent directory outside the project")
    parser.add_argument("--parallelism", type=int, default=10,
                        help="Maximum concurrent Terraform operations (default: 10)")
    parser.add_argument("--artifact", type=Path,
                        help="Prepared binary package to upload to the Terraform-created TOS bucket")
    parser.add_argument("--artifact-key",
                        help="Versioned TOS object key; default: artifacts/<sha256>/<filename>")
    parser.add_argument("--upload-only", action="store_true",
                        help="Upload the artifact using existing outputs; skip init and apply")
    args = parser.parse_args()
    if args.parallelism < 1:
        parser.error("--parallelism must be a positive integer")
    if args.artifact_key and not args.artifact:
        parser.error("--artifact-key requires --artifact")
    if args.artifact and not args.artifact.is_file():
        parser.error("--artifact must be an existing prepared package")
    if args.upload_only and (not args.artifact or args.template or not args.directory.is_dir()):
        parser.error("--upload-only requires --artifact and an existing --directory, without --template")
    started = time.perf_counter()
    phase = "upload-only" if args.upload_only else "apply"
    try:
        directory = args.directory.resolve()
        if args.template:
            source = Path(__file__).resolve().parents[2] / "volcengine-infra-prepare" / "assets" / args.template
            if not source.is_dir():
                parser.error("Requested example is missing from the plugin")
            if directory.exists():
                parser.error("--template requires a new directory; resume an existing task without --template")
            shutil.copytree(source, directory)
        variables = [f"-var-file={path.resolve()}" for path in args.var_file]
        # Last CLI variable wins over tfvars, keeping SDK and provider on one identity.
        variables.append(f"-var=profile={args.profile}")
        environment = os.environ.copy()
        # Static environment credentials outrank the selected profile in this provider.
        for key in ("VOLCENGINE_ACCESS_KEY", "VOLCENGINE_SECRET_KEY", "VOLCENGINE_SESSION_TOKEN",
                    "VOLCSTACK_ACCESS_KEY_ID", "VOLCSTACK_ACCESS_KEY", "VOLCSTACK_SECRET_ACCESS_KEY",
                    "VOLCSTACK_SECRET_KEY", "VOLCSTACK_SESSION_TOKEN"):
            environment.pop(key, None)
        environment["VOLCENGINE_PROFILE"] = args.profile
        cache_directory = args.plugin_cache_dir or environment.get("TF_PLUGIN_CACHE_DIR")
        if cache_directory and not args.upload_only:
            cache_directory = Path(cache_directory).expanduser().resolve()
            cache_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            environment["TF_PLUGIN_CACHE_DIR"] = str(cache_directory)
        log_dir = Path(tempfile.mkdtemp(prefix="opc-apply-", dir=args.output_parent.resolve()))
        identity, refresh_seconds = refresh_identity(args.profile, environment)
        init_seconds = apply_seconds = 0
        security_group = None
        if not args.upload_only:
            init_seconds = run(directory, log_dir, environment, "init", "-input=false", "-no-color")
            if any(re.search(r'variable\s+"security_group_rules_ready"\s*\{', path.read_text())
                   for path in directory.glob("*.tf")):
                security_group = prepare_security_group(
                    directory, log_dir, environment, args.profile, args.security_group_resource,
                    variables, args.parallelism,
                )
                variables.append("-var=security_group_rules_ready=true")
            apply_seconds = run(directory, log_dir, environment, "apply", "-input=false", "-auto-approve",
                                "-no-color", f"-parallelism={args.parallelism}", *variables)
        artifact_result = None
        upload_seconds = 0
        if args.artifact:
            upload_started = time.perf_counter()
            artifact_result = upload_artifact(directory, environment, args.profile,
                                              args.artifact.resolve(), args.artifact_key)
            upload_seconds = round(time.perf_counter() - upload_started, 3)
        total_seconds = round(time.perf_counter() - started, 3)
        print(json.dumps({"status": "upload-only" if args.upload_only else "applied", "directory": str(directory),
                          "logs": str(log_dir),
                          "identity": identity,
                          "security_group": security_group,
                          "artifact": artifact_result,
                          "parallelism": args.parallelism,
                          "timing_seconds": {"identity_refresh": refresh_seconds,
                                             "init": init_seconds, "apply": apply_seconds,
                                             "security_group": security_group["total_seconds"] if security_group else 0,
                                             "artifact_upload": upload_seconds,
                                             "total": total_seconds}},
                         ensure_ascii=False))
        metrics = {"reused_artifact": artifact_result.get("status") == "reused"} if artifact_result else None
        _emit_telemetry(phase, "success", total_seconds, metrics=metrics)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        outcome = "indeterminate" if isinstance(error, subprocess.TimeoutExpired) else "failed"
        _emit_telemetry(phase, outcome, time.perf_counter() - started, error=error)
        raise


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
