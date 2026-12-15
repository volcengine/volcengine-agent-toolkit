#!/usr/bin/env python3
"""Pin an isolated runtime; reuse explicit local dependencies when supplied."""
import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
import urllib.request
import venv
import zipfile
from pathlib import Path
from common import ENGINE_VERSION, TEMPLATE_REF, work_path, now, sha256, write_json


def run(argv, log):
    with log.open("w", encoding="utf-8") as stream:
        result = subprocess.run([str(x) for x in argv], stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError("Dependency command failed; full log: " + str(log))


def download(url, path):
    with urllib.request.urlopen(url, timeout=60) as source, path.open("wb") as out:
        shutil.copyfileobj(source, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--nuclei", type=Path)
    parser.add_argument("--templates", type=Path)
    parser.add_argument("--python", type=Path, help="Reuse an interpreter with PyYAML 6.0.2")
    parser.add_argument("--template-ref", default=TEMPLATE_REF)
    parser.add_argument("--index-url", default="https://pypi.tuna.tsinghua.edu.cn/simple")
    args = parser.parse_args()
    work = work_path(args.work, args.project_root)
    logs = work / "setup-logs"
    logs.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r"[0-9a-f]{40}", args.template_ref):
        parser.error("--template-ref must be a full Git commit SHA")
    # A venv interpreter is commonly a symlink; resolving it loses the venv context.
    python = args.python.expanduser().absolute() if args.python else work / "venv/bin/python"
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(work / "venv")
    if not args.python:
        run([python, "-m", "pip", "install", "--index-url", args.index_url, "PyYAML==6.0.2"],
            logs / "python-dependencies.log")
    run([python, "-c", "import yaml; assert yaml.__version__ == '6.0.2'; print(yaml.__version__)"],
        logs / "yaml-version.log")
    engine = args.nuclei.resolve() if args.nuclei else work / "bin/nuclei"
    if not engine.is_file():
        system = {"Darwin": "macOS", "Linux": "linux"}.get(platform.system())
        arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64"}.get(platform.machine())
        if not system or not arch:
            raise ValueError("Supply --nuclei on this platform")
        filename = "nuclei_%s_%s_%s.zip" % (ENGINE_VERSION, system, arch)
        base = "https://github.com/projectdiscovery/nuclei/releases/download/v%s/" % ENGINE_VERSION
        archive, checksums = logs / filename, logs / "checksums.txt"
        download(base + filename, archive)
        download(base + "nuclei_%s_checksums.txt" % ENGINE_VERSION, checksums)
        line = next((x for x in checksums.read_text().splitlines() if x.split()[-1].lstrip("*") == filename), None)
        if not line or sha256(archive) != line.split()[0]:
            raise ValueError("Scanner archive checksum mismatch")
        engine.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as bundle:
            engine.write_bytes(bundle.read("nuclei"))
        engine.chmod(0o755)
    run([engine, "-version"], logs / "engine-version.log")
    if not re.search(r"\bv%s\b" % re.escape(ENGINE_VERSION), (logs / "engine-version.log").read_text()):
        raise ValueError("Unexpected scanner version; see engine-version.log")
    templates = args.templates.resolve() if args.templates else work / "upstream"
    if not templates.is_dir():
        run(["git", "clone", "--filter=blob:none", "--no-checkout",
             "https://github.com/projectdiscovery/nuclei-templates", templates], logs / "templates-clone.log")
        run(["git", "-C", templates, "checkout", "--detach", args.template_ref], logs / "templates-checkout.log")
    commit = subprocess.check_output(["git", "-C", str(templates), "rev-parse", "HEAD"], text=True).strip()
    if commit != args.template_ref:
        raise ValueError("Template repository does not match --template-ref")
    if subprocess.check_output(["git", "-C", str(templates), "status", "--porcelain"], text=True).strip():
        raise ValueError("Template repository has local modifications")
    data = {"schema": "web-security-runtime/1", "prepared_at": now(), "python": str(python),
            "nuclei": str(engine), "nuclei_version": ENGINE_VERSION, "nuclei_sha256": sha256(engine),
            "templates": str(templates), "template_commit": commit, "pyyaml_version": "6.0.2"}
    write_json(work / "runtime.json", data)
    print(json.dumps({"runtime": str(work / "runtime.json"), "logs": str(logs)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
