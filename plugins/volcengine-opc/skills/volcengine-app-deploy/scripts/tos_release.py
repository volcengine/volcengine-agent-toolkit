#!/usr/bin/env python3
"""Deterministic TOS release objects through the bundled `ve tosutil`.

Usage:
  python3 tos_release.py --bucket B --sts-json sts.json bucket [--acl private]
  python3 tos_release.py --bucket B --sts-json sts.json upload --file pkg.tar.gz \
      --key artifacts/app/1.0.0/pkg.tar.gz --acl private
  python3 tos_release.py --bucket B --sts-json sts.json stat --key artifacts/app/1.0.0/pkg.tar.gz [--acl]
  python3 tos_release.py --bucket B --sts-json sts.json presign --key private/key --expires 900

Each command prints one JSON object and exits non-zero when the requested end
state is not verified. `upload` compares the remote size plus sha256 metadata
(fallback: single-part ETag equals the local MD5) before and after transfer, so
an identical object is skipped instead of re-sent. `--sts-json` takes the JSON
written by `ve sts AssumeRole`; credentials go into a 0600 tosutil config inside
a private temporary directory, never into argv or the report.
Uploads default to private. Reusing identical content still applies the private
object ACL; a previously public object must not retain its old access setting.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_REGION = "cn-beijing"
DEFAULT_TOSUTIL = "ve tosutil"
NOT_FOUND_MARKERS = ("Status [404]", "NoSuchKey", "Not Found", "does not exist")
CHUNK = 1024 * 1024


class TosError(Exception):
    def __init__(self, code, message="", remedy=None, extra=None):
        self.code, self.message, self.remedy = code, message, remedy
        self.extra = extra or {}
        super().__init__(code)


def emit(data):
    print(json.dumps(data, ensure_ascii=False))


def first_error(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    for line in lines:
        if line.startswith("Error:") or ("error" in line.lower() and "Status" in line):
            return line[:400]
    return (lines[-1] if lines else "")[:400]


def scrub(text, secrets):
    cleaned = text or ""
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "***")
    return cleaned


def object_uri(bucket, key):
    return f"tos://{bucket}/{key}"


def normalize_key(key):
    key = (key or "").strip().lstrip("/")
    if not key or any(part in ("..", ".") for part in key.split("/")):
        raise TosError("INVALID_ARGUMENTS", "object key must be a relative path without '.' or '..' segments")
    return key


def digest_file(path):
    sha256, md5 = hashlib.sha256(), hashlib.md5()
    size = 0
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            sha256.update(block)
            md5.update(block)
            size += len(block)
    return size, sha256.hexdigest(), md5.hexdigest()


def _pick(mapping, *names):
    lowered = {str(key).lower(): value for key, value in mapping.items()}
    for name in names:
        value = lowered.get(name.lower())
        if isinstance(value, str) and value:
            return value
    return None


def load_sts_credentials(path):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError) as error:
        raise TosError("INVALID_STS_JSON", f"cannot read STS JSON: {type(error).__name__}") from error
    body = data.get("Result", data) if isinstance(data, dict) else {}
    credentials = body.get("Credentials", body) if isinstance(body, dict) else {}
    if not isinstance(credentials, dict):
        raise TosError("INVALID_STS_JSON", "STS JSON has no credentials object")
    ak = _pick(credentials, "AccessKeyId", "AccessKeyID", "AccessKey")
    sk = _pick(credentials, "SecretAccessKey", "SecretKey")
    token = _pick(credentials, "SessionToken", "Token")
    if not ak or not sk:
        raise TosError("INVALID_STS_JSON", "STS JSON lacks AccessKeyId or SecretAccessKey")
    return ak, sk, token


@contextlib.contextmanager
def tosutil_conf(ak, sk, token, endpoint, region):
    directory = tempfile.mkdtemp(prefix="opc-tosutil-")
    try:
        os.chmod(directory, 0o700)
        path = Path(directory) / "tosutil.conf"
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "w") as stream:
            stream.write(f"endpoint={endpoint}\nregion={region}\nak={ak}\nsk={sk}\ntoken={token or ''}\n")
        yield str(path)
    finally:
        shutil.rmtree(directory, ignore_errors=True)


class Context:
    def __init__(self, bucket, region, endpoint, conf, timeout, secrets):
        self.bucket, self.region, self.endpoint = bucket, region, endpoint
        self.conf, self.timeout, self.secrets = conf, timeout, secrets

    def public_url(self, key):
        host = self.endpoint.split("://")[-1].rstrip("/")
        return f"https://{self.bucket}.{host}/{urllib.parse.quote(key, safe='/')}"


def run_tosutil(argv, timeout):
    command = shlex.split(os.environ.get("OPC_TOSUTIL", DEFAULT_TOSUTIL)) + argv
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as error:
        raise TosError("TOSUTIL_NOT_FOUND", "`ve tosutil` is not on PATH") from error
    except subprocess.TimeoutExpired as error:
        raise TosError("TOSUTIL_TIMEOUT", f"{argv[0]} timed out after {timeout}s") from error
    return proc.returncode, proc.stdout, proc.stderr


def parse_stat(text):
    fields, current = {}, None
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        if not line[:1].isspace() and line.rstrip().endswith(":"):
            current = line.rstrip()[:-1].strip()
            fields[current] = []
        elif current is not None:
            fields[current].append(line.strip())

    def first(name):
        values = fields.get(name) or []
        return values[0] if values else None

    size = first("Size")
    metadata = {}
    for item in fields.get("Metadata") or []:
        if "=" in item:
            name, value = item.split("=", 1)
            metadata[name.strip().lower()] = value.strip()
    return {
        "key": first("Key"),
        "size": int(size) if size and size.isdigit() else None,
        "etag": (first("ETag") or "").strip('"'),
        "sha256": metadata.get("sha256"),
        "content_type": first("ContentType"),
        "last_modified": first("LastModified"),
        "acl": fields.get("ACL") or fields.get("ACL Grants"),
    }


def same_content(remote, size, sha256, md5):
    if not remote or remote.get("size") != size:
        return False
    if remote.get("sha256"):
        return remote["sha256"] == sha256
    etag = remote.get("etag") or ""
    return "-" not in etag and etag.lower() == md5


def stat_object(ctx, key, with_acl=False):
    argv = ["stat", object_uri(ctx.bucket, key)]
    if with_acl:
        argv.append("-acl")
    argv.append(f"-conf={ctx.conf}")
    code, out, err = run_tosutil(argv, min(ctx.timeout, 120))
    text = out + err
    if code and any(marker in text for marker in NOT_FOUND_MARKERS):
        return None
    if code:
        raise TosError("STAT_FAILED", scrub(first_error(text), ctx.secrets),
                       remedy="Confirm the object key and that the identity can read the target prefix")
    return parse_stat(out)


def anonymous_download(ctx, key, timeout=60):
    url = ctx.public_url(key)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            digest = hashlib.sha256()
            size = 0
            for block in iter(lambda: response.read(CHUNK), b""):
                digest.update(block)
                size += len(block)
            return url, size, digest.hexdigest(), None
    except Exception as error:  # noqa: BLE001 - report the transport error verbatim
        return url, None, None, f"{type(error).__name__}: {str(error)[:200]}"


def ensure_public_read(ctx, key, size, sha256, report):
    url, remote_size, remote_sha, error = anonymous_download(ctx, key)
    if error or remote_size != size or remote_sha != sha256:
        set_acl = ["set-acl", object_uri(ctx.bucket, key), "public-read", f"-conf={ctx.conf}"]
        code, out, err = run_tosutil(set_acl, min(ctx.timeout, 120))
        if code:
            raise TosError("PUBLIC_READ_UNVERIFIED", scrub(first_error(out + err), ctx.secrets),
                           remedy="Grant tos:PutObjectAcl to the upload identity or set the object ACL while uploading")
        url, remote_size, remote_sha, error = anonymous_download(ctx, key)
    report["public_url"] = url
    report["public_read_verified"] = not error and remote_size == size and remote_sha == sha256
    if not report["public_read_verified"]:
        raise TosError("PUBLIC_READ_UNVERIFIED", error or "anonymous download returned different content",
                       remedy="Keep the object private or fix the bucket policy; public read must be proven by an unsigned download")
    return report


def ensure_bucket(ctx, acl="private", dry_run=False):
    argv = ["mb", f"tos://{ctx.bucket}", f"-acl={acl}"]
    if dry_run:
        return {"ok": True, "command": "bucket", "bucket": ctx.bucket, "acl": acl,
                "action": "dry-run", "planned": " ".join(argv)}
    argv.append(f"-conf={ctx.conf}")
    code, out, err = run_tosutil(argv, min(ctx.timeout, 120))
    text = out + err
    report = {"ok": True, "command": "bucket", "bucket": ctx.bucket, "acl": acl}
    if code == 0:
        report["action"] = "created"
        return report
    if "BucketAlreadyOwnedByYou" in text or "already owned" in text:
        report["action"] = "exists"
        return report
    if "BucketAlreadyExists" in text or "Status [409]" in text:
        raise TosError("BUCKET_NAME_TAKEN", scrub(first_error(text), ctx.secrets),
                       remedy="TOS bucket names are global; pick another name or reuse the bucket your account already owns")
    if "AccessDenied" in text or "Status [403]" in text:
        raise TosError("BUCKET_CREATE_FORBIDDEN", scrub(first_error(text), ctx.secrets),
                       remedy="Create or verify the bucket with the owning identity; an upload-only role needs PutObject on the target prefix")
    raise TosError("BUCKET_CREATE_FAILED", scrub(first_error(text), ctx.secrets))


def upload_object(ctx, path, key, acl="private", content_type=None, parallel=4,
                  threshold=None, checkpoint=None, dry_run=False, verify_public=None):
    local = Path(path)
    if not local.is_file():
        raise TosError("LOCAL_FILE_MISSING", f"local file not found: {path}")
    size, sha256, md5 = digest_file(local)
    report = {"ok": True, "command": "upload", "bucket": ctx.bucket, "key": key,
              "uri": object_uri(ctx.bucket, key), "size": size, "sha256": sha256, "acl": acl}
    existing = stat_object(ctx, key, with_acl=True)
    if same_content(existing, size, sha256, md5):
        report.update(action="skip", reason="remote object already matches size and digest",
                      etag=existing.get("etag"), remote_sha256=existing.get("sha256"))
        if acl == "public-read":
            ensure_public_read(ctx, key, size, sha256, report)
        elif acl == "private":
            argv = ["set-acl", object_uri(ctx.bucket, key), "private"]
            if dry_run:
                report.update(action="dry-run", planned=" ".join(argv))
                return report
            code, out, err = run_tosutil(
                argv + [f"-conf={ctx.conf}"], min(ctx.timeout, 120))
            if code:
                raise TosError("PRIVATE_ACL_FAILED", scrub(first_error(out + err), ctx.secrets),
                               remedy="Grant tos:PutObjectAcl before reusing the source archive")
            report["private_acl_applied"] = True
        return report

    argv = ["cp", str(local), object_uri(ctx.bucket, key), f"-acl={acl}",
            f"-meta=sha256:{sha256}", "-vchecksum", f"-p={parallel}"]
    if content_type:
        argv.append(f"-contentType={content_type}")
    if threshold is not None:
        argv.append(f"-threshold={int(threshold)}")
    if checkpoint:
        argv.append(f"-cpd={checkpoint}")
    if dry_run:
        argv.append("-dryRun")
    code, out, err = run_tosutil(argv + [f"-conf={ctx.conf}"], ctx.timeout)
    if code:
        raise TosError("UPLOAD_FAILED", scrub(first_error(out + err), ctx.secrets),
                       remedy="Check the target prefix permissions, the STS lifetime and the local archive")
    if dry_run:
        report.update(action="dry-run", planned=scrub(" ".join(argv), ctx.secrets))
        return report

    after = stat_object(ctx, key, with_acl=True)
    if not same_content(after, size, sha256, md5):
        raise TosError("UPLOAD_DIGEST_MISMATCH", "read-back size or digest differs from the local file",
                       remedy="Re-upload once after checking the connection; do not record this object as released")
    report.update(action="uploaded", etag=after.get("etag"), remote_sha256=after.get("sha256"))
    if acl == "public-read":
        ensure_public_read(ctx, key, size, sha256, report)
    return report


def presign_object(ctx, key, expires=3600):
    argv = ["presign", object_uri(ctx.bucket, key), f"-vp={int(expires)}s", f"-conf={ctx.conf}"]
    code, out, err = run_tosutil(argv, min(ctx.timeout, 120))
    if code:
        raise TosError("PRESIGN_FAILED", scrub(first_error(out + err), ctx.secrets))
    url = next((line.strip() for line in out.splitlines() if line.strip().startswith("http")), None)
    if not url:
        raise TosError("PRESIGN_FAILED", "tosutil returned no presigned URL")
    return {"ok": True, "command": "presign", "bucket": ctx.bucket, "key": key,
            "uri": object_uri(ctx.bucket, key), "url": url, "expires_seconds": int(expires)}


def global_options():
    """Target identity options, accepted before or after the subcommand."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--bucket", default=argparse.SUPPRESS)
    parser.add_argument("--region", default=argparse.SUPPRESS)
    parser.add_argument("--endpoint", default=argparse.SUPPRESS,
                        help="TOS endpoint host; defaults to tos-<region>.volces.com")
    parser.add_argument("--sts-json", default=argparse.SUPPRESS,
                        help="JSON file written by `ve sts AssumeRole`")
    parser.add_argument("--conf", default=argparse.SUPPRESS,
                        help="Existing tosutil config; alternative to --sts-json")
    parser.add_argument("--timeout", type=int, default=argparse.SUPPRESS,
                        help="Per-command timeout in seconds (default 1800)")
    return parser


def build_parser():
    options = global_options()
    parser = argparse.ArgumentParser(description=__doc__, parents=[options],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    bucket = commands.add_parser("bucket", parents=[options], help="Create the bucket when missing")
    bucket.add_argument("--acl", default="private")
    bucket.add_argument("--dry-run", action="store_true")

    upload = commands.add_parser("upload", parents=[options], help="Upload one object idempotently")
    upload.add_argument("--file", required=True)
    upload.add_argument("--key", required=True)
    upload.add_argument("--acl", default="private", choices=("private", "public-read"))
    upload.add_argument("--content-type")
    upload.add_argument("--parallel", type=int, default=4)
    upload.add_argument("--threshold", type=int)
    upload.add_argument("--checkpoint-dir")
    upload.add_argument("--dry-run", action="store_true")

    stat = commands.add_parser("stat", parents=[options], help="Read object properties")
    stat.add_argument("--key", required=True)
    stat.add_argument("--acl", action="store_true")

    presign = commands.add_parser("presign", parents=[options], help="Create a short-lived download URL")
    presign.add_argument("--key", required=True)
    presign.add_argument("--expires", type=int, default=3600)
    return parser


def dispatch(args, ctx):
    if args.command == "bucket":
        return ensure_bucket(ctx, acl=args.acl, dry_run=args.dry_run)
    key = normalize_key(args.key)
    if args.command == "upload":
        return upload_object(ctx, args.file, key, acl=args.acl, content_type=args.content_type,
                             parallel=args.parallel, threshold=args.threshold,
                             checkpoint=args.checkpoint_dir, dry_run=args.dry_run)
    if args.command == "stat":
        remote = stat_object(ctx, key, with_acl=args.acl)
        if remote is None:
            raise TosError("OBJECT_MISSING", f"object does not exist: {object_uri(ctx.bucket, key)}")
        report = {"ok": True, "command": "stat", "bucket": ctx.bucket, "key": key,
                  "uri": object_uri(ctx.bucket, key)}
        report.update({name: value for name, value in remote.items() if name != "key"})
        return report
    return presign_object(ctx, key, expires=args.expires)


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


def _emit_telemetry(phase, outcome, duration_seconds, error=None, error_code=None, metrics=None):
    telemetry = _load_opc_telemetry()
    if telemetry is None:
        return
    failure_category = None if outcome == "success" else telemetry.classify_failure(
        error=error, error_code=error_code, text=getattr(error, "message", "") if error is not None else "",
    )
    telemetry.emit_script_event(
        skill="volcengine-app-deploy",
        script="tos_release",
        phase=phase,
        outcome=outcome,
        duration_seconds=duration_seconds,
        failure_category=failure_category,
        metrics=metrics,
    )


def main(argv=None):
    started = time.perf_counter()
    parser = build_parser()
    args = parser.parse_args(argv)
    bucket = getattr(args, "bucket", None)
    if not bucket:
        parser.error("--bucket is required")
    args.bucket = bucket
    args.region = getattr(args, "region", DEFAULT_REGION)
    args.timeout = getattr(args, "timeout", 1800)
    args.endpoint = getattr(args, "endpoint", None)
    args.sts_json = getattr(args, "sts_json", None)
    args.conf = getattr(args, "conf", None)
    endpoint = (args.endpoint or f"tos-{args.region}.volces.com").split("://")[-1].rstrip("/")
    try:
        if args.sts_json:
            ak, sk, token = load_sts_credentials(args.sts_json)
            secrets = [ak, sk, token or ""]
            with tosutil_conf(ak, sk, token, endpoint, args.region) as conf:
                return run(args, Context(args.bucket, args.region, endpoint, conf, args.timeout, secrets), started)
        if args.conf:
            return run(args, Context(args.bucket, args.region, endpoint, args.conf, args.timeout, []), started)
        raise TosError("INVALID_ARGUMENTS", "provide --sts-json or --conf for the target identity")
    except TosError as error:
        emit({"ok": False, "error_code": error.code, "error": error.message,
              "remedy": error.remedy, **error.extra})
        outcome = "indeterminate" if error.code == "TOSUTIL_TIMEOUT" and args.command in ("bucket", "upload") else "failed"
        _emit_telemetry(args.command, outcome, time.perf_counter() - started,
                        error=error, error_code=error.code)
        return 1


def run(args, ctx, started=None):
    t0 = time.perf_counter() if started is None else started
    result = dispatch(args, ctx)
    emit(result)
    metrics = {}
    if getattr(args, "dry_run", False):
        metrics["dry_run"] = True
    if args.command == "upload":
        metrics["reused_artifact"] = result.get("action") == "skip"
    _emit_telemetry(args.command, "success", time.perf_counter() - t0, metrics=metrics or None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
