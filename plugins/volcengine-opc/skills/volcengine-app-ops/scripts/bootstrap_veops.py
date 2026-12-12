#!/usr/bin/env python3
"""Install the official production veops-cli binary and manifest-provided skills."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
from urllib.parse import urljoin, urlparse

TOS_BASE = "https://veops-cli.tos-cn-beijing.volces.com/public"
INSTALL_GUIDE_URL = f"{TOS_BASE}/install.md"
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

ValidatedFile = tuple[str, str, str]
ValidatedPackage = tuple[str, list[ValidatedFile]]
StagedPackage = tuple[str, Path, int]


def fetch_bytes(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.read()


def resolve_release_url(value: str, tos_base: str, kind: str) -> str:
    base_url = f"{tos_base.rstrip('/')}/"
    base = urlparse(base_url)
    if base.scheme != "https" or not base.netloc:
        raise ValueError(f"TOS base URL must use HTTPS: {tos_base}")
    resolved = urlparse(urljoin(base_url, value.strip()))
    if resolved.scheme != "https" or resolved.netloc != base.netloc:
        raise ValueError(f"{kind} URL must stay on the configured TOS origin: {value}")
    return resolved.geturl()


def resolve_manifest_url(manifest_url: str, tos_base: str) -> str:
    return resolve_release_url(manifest_url, tos_base, "Manifest")


def resolve_artifact_url(artifact_url: str, tos_base: str) -> str:
    return resolve_release_url(artifact_url, tos_base, "Artifact")


def resolve_skill_file_url(file_url: str, tos_base: str) -> str:
    return resolve_release_url(file_url, tos_base, "Skill file")


def load_manifest(tos_base: str) -> dict:
    latest_url = f"{tos_base.rstrip('/')}/latest.json"
    latest = json.loads(fetch_bytes(latest_url).decode("utf-8"))
    manifest_url = latest.get("manifest_url") if isinstance(latest, dict) else None
    if not isinstance(manifest_url, str) or not manifest_url.strip():
        raise ValueError(f"Latest release metadata is missing manifest_url: {latest_url}")
    resolved_url = resolve_manifest_url(manifest_url, tos_base)
    manifest = json.loads(fetch_bytes(resolved_url).decode("utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError(f"Release manifest must be a JSON object: {resolved_url}")
    return manifest


def detect_asset_key() -> str:
    sys_name = platform.system().lower()
    if sys_name not in ("darwin", "linux"):
        raise RuntimeError(f"Unsupported OS: {sys_name}")
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        arch = "amd64"
    elif machine in ("arm64", "aarch64"):
        arch = "arm64"
    else:
        raise RuntimeError(f"Unsupported architecture: {machine}")
    return f"{sys_name}-{arch}"


def choose_bindir(explicit: Path | None) -> Path:
    if explicit:
        return explicit.expanduser().resolve()
    existing = shutil.which("veops-cli")
    if existing:
        parent = Path(existing).resolve().parent
        if os.access(parent, os.W_OK):
            return parent
    default_sys = Path("/usr/local/bin")
    if default_sys.is_dir() and os.access(default_sys, os.W_OK):
        return default_sys
    return (Path.home() / ".local" / "bin").resolve()


def validate_manifest_skills(manifest: dict, tos_base: str) -> list[ValidatedPackage]:
    skills = manifest.get("skills")
    legacy_format = skills is None
    if legacy_format:
        legacy = manifest.get("skill")
        skills = [legacy] if legacy else []
    if not isinstance(skills, list):
        raise ValueError("Manifest skills must be an array")

    validated: list[ValidatedPackage] = []
    seen_names: set[str] = set()
    for pkg in skills:
        if not isinstance(pkg, dict):
            raise ValueError(f"Invalid skill package entry: {pkg!r}")
        name = pkg.get("name")
        if legacy_format and ("name" not in pkg or name is None):
            name = "veops-cli"
        if not isinstance(name, str) or not NAME_RE.fullmatch(name) or name in seen_names:
            raise ValueError(f"Invalid or duplicate skill name in manifest: {name}")
        seen_names.add(name)

        files = pkg.get("files")
        if not isinstance(files, list):
            raise ValueError(f"Package {name} files must be an array")
        checked_files: list[ValidatedFile] = []
        seen_paths: set[str] = set()
        has_skill_md = False
        for item in files:
            if not isinstance(item, dict):
                raise ValueError(f"Invalid file entry in {name}: {item!r}")
            rel = item.get("path")
            url = item.get("url")
            expected = item.get("sha256")
            if (
                not isinstance(rel, str)
                or not rel
                or rel.startswith("/")
                or "\\" in rel
                or any(part in ("", ".", "..") for part in rel.split("/"))
            ):
                raise ValueError(f"Invalid file path in {name}: {rel!r}")
            if rel in seen_paths:
                raise ValueError(f"Duplicate path in {name}: {rel}")
            seen_paths.add(rel)
            if rel == "SKILL.md":
                has_skill_md = True
            if not isinstance(url, str) or not url.strip():
                raise ValueError(f"Missing file URL in {name}/{rel}")
            if not isinstance(expected, str) or not SHA256_RE.fullmatch(expected):
                raise ValueError(f"Invalid SHA256 in {name}/{rel}: {expected!r}")
            checked_files.append(
                (rel, resolve_skill_file_url(url, tos_base), expected.lower())
            )
        if not has_skill_md:
            raise ValueError(f"Package {name} missing SKILL.md")
        validated.append((name, checked_files))
    return validated


def stage_manifest_skills(
    packages: list[ValidatedPackage], staging_root: Path
) -> list[StagedPackage]:
    staged: list[StagedPackage] = []
    for name, files in packages:
        pkg_dir = staging_root / name
        for rel, url, expected in files:
            data = fetch_bytes(url)
            actual = hashlib.sha256(data).hexdigest()
            if actual != expected:
                raise RuntimeError(
                    f"SHA256 mismatch for {name}/{rel}: expected={expected} actual={actual}"
                )
            target = pkg_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        staged.append((name, pkg_dir, len(files)))
    return staged


def install_staged_skills(packages: list[StagedPackage], project: bool) -> list[dict]:
    if packages and not shutil.which("npx"):
        raise RuntimeError("Missing required command: npx (install Node.js/npm to install skills)")
    installed = []
    for name, pkg_dir, count in packages:
        cmd = ["npx", "-y", "skills", "add", str(pkg_dir), "-y", "--copy"]
        if not project:
            cmd.insert(5, "-g")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(
                f"Failed to install skill {name}: {(proc.stderr or proc.stdout).strip()[-500:]}"
            )
        installed.append({"name": name, "files": count})
    return installed


def cmd_install_cli(args: argparse.Namespace, manifest: dict | None = None) -> dict:
    manifest = manifest or load_manifest(args.tos_base)
    asset_key = detect_asset_key()
    artifact = (manifest.get("artifacts") or {}).get(asset_key) or {}
    url = artifact.get("url") or ""
    expected_sha = artifact.get("sha256") or ""
    if not url or not expected_sha:
        raise RuntimeError(f"No veops-cli artifact for {asset_key} in manifest")
    url = resolve_artifact_url(url, args.tos_base)

    bindir = choose_bindir(args.bindir)
    bindir.mkdir(parents=True, exist_ok=True)
    dest = bindir / "veops-cli"

    data = fetch_bytes(url)
    actual_sha = hashlib.sha256(data).hexdigest()
    if actual_sha != expected_sha:
        raise RuntimeError(f"SHA256 mismatch: expected={expected_sha} actual={actual_sha}")

    with tempfile.NamedTemporaryFile(dir=bindir, prefix=".veops-cli-", delete=False) as tf:
        tf.write(data)
        tmp_path = Path(tf.name)
    try:
        tmp_path.chmod(tmp_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        tmp_path.replace(dest)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    ver = subprocess.run([str(dest), "version"], capture_output=True, text=True, check=True).stdout.strip()
    return {
        "installed_path": str(dest),
        "asset_key": asset_key,
        "version": manifest.get("version"),
        "sha256": actual_sha,
        "cli_version_output": ver,
    }


def cmd_sync_skills(args: argparse.Namespace, manifest: dict | None = None) -> dict:
    manifest = manifest or load_manifest(args.tos_base)
    packages = validate_manifest_skills(manifest, args.tos_base)
    if packages and not shutil.which("npx"):
        raise RuntimeError("Missing required command: npx (install Node.js/npm to install skills)")
    with tempfile.TemporaryDirectory(prefix="veops-skills-") as temp_dir:
        staged = stage_manifest_skills(packages, Path(temp_dir))
        installed = install_staged_skills(staged, project=args.project)
    return {
        "source": "production-manifest",
        "manifest_version": manifest.get("version"),
        "manifest_published_at": manifest.get("published_at"),
        "scope": "project" if args.project else "global",
        "installed": installed,
    }


def cmd_check(args: argparse.Namespace) -> dict:
    cli_path = shutil.which("veops-cli")
    cli_info: dict = {"found": bool(cli_path), "path": cli_path}
    if cli_path:
        v = subprocess.run([cli_path, "version"], capture_output=True, text=True)
        cli_info["version_output"] = v.stdout.strip() if v.returncode == 0 else v.stderr.strip()
        d = subprocess.run([cli_path, "doctor"], capture_output=True, text=True)
        try:
            cli_info["doctor"] = json.loads(d.stdout).get("data")
        except Exception:
            cli_info["doctor_raw"] = (d.stdout or d.stderr).strip()[:500]
    return {"veops_cli": cli_info}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, epilog=f"Official guide: {INSTALL_GUIDE_URL}")
    parser.add_argument("--tos-base", default=TOS_BASE, help="Official TOS public base URL")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cli = sub.add_parser("install-cli", help="Download, verify, and install the production CLI")
    p_cli.add_argument("--bindir", type=Path, default=None)

    p_sk = sub.add_parser("sync-skills", help="Download, verify, and install production manifest skills")
    p_sk.add_argument("--project", action="store_true", help="Install to current project instead of global (-g)")

    sub.add_parser("check", help="Check local veops-cli version, doctor, and installed skills")

    p_all = sub.add_parser("bootstrap", help="Install the production CLI and all manifest skills, then check")
    p_all.add_argument("--bindir", type=Path, default=None)
    p_all.add_argument("--project", action="store_true", help="Install skills to current project instead of global (-g)")

    args = parser.parse_args()
    if args.cmd == "install-cli":
        result = cmd_install_cli(args)
    elif args.cmd == "sync-skills":
        result = cmd_sync_skills(args)
    elif args.cmd == "check":
        result = cmd_check(args)
    else:
        manifest = load_manifest(args.tos_base)
        result = {
            "install_cli": cmd_install_cli(args, manifest=manifest),
            "sync_skills": cmd_sync_skills(args, manifest=manifest),
            "check": cmd_check(args),
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
