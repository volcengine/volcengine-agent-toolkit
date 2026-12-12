#!/usr/bin/env python3
"""Prepare an isolated scanner environment and retain full installation logs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import venv
from runtime import run_process, scanner_environment, scanner_version


def run(command, log, env=None, timeout=600):
    with log.open("w") as stream:
        try:
            result = run_process(command, stdout=stream, stderr=subprocess.STDOUT, env=env, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Command timed out after {timeout} seconds; see {log}") from None
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}); see {log}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", required=True, type=Path)
    parser.add_argument("--uv", type=Path)
    parser.add_argument("--ca-bundle", type=Path, help="Trusted CA file for scanner startup")
    args = parser.parse_args()
    destination = args.env.resolve()
    skill = Path(__file__).resolve().parents[1]
    if destination == skill or skill in destination.parents:
        parser.error("Keep runtime environments outside the skill directory.")
    logs = destination.parent / (destination.name + "-setup-logs")
    logs.mkdir(parents=True, exist_ok=True)
    uv = args.uv.resolve(strict=True) if args.uv else None
    python = destination / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if uv is None and (sys.version_info < (3, 10) or (python.exists() and not (destination / "bin/pip").exists())):
        installer = destination.parent / (destination.name + "-installer")
        venv.EnvBuilder(with_pip=True).create(installer)
        installer_python = installer / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        run([str(installer_python), "-m", "pip", "install", "uv==0.13.12",
             "--index-url", os.environ.get("PIP_INDEX_URL", "https://pypi.tuna.tsinghua.edu.cn/simple")],
            logs / "uv-install.log")
        uv = installer / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv")
    if not python.exists():
        if uv:
            run([str(uv), "venv", "--python", "3.12.16", str(destination)], logs / "python-install.log")
        else:
            venv.EnvBuilder(with_pip=True).create(destination)
    requirements = skill / "assets/requirements.txt"
    install = [str(uv), "pip", "install", "--python", str(python)] if uv else [str(python), "-m", "pip", "install"]
    run(install + ["--index-url", os.environ.get("PIP_INDEX_URL", "https://pypi.tuna.tsinghua.edu.cn/simple"),
                   "-r", str(requirements)], logs / "dependencies.log")
    engine = destination / ("Scripts/semgrep.exe" if os.name == "nt" else "bin/semgrep")
    scanner_env, runtime = scanner_environment(logs / "runtime", engine, args.ca_bundle)
    try:
        result, version = scanner_version(engine, logs / "version.log", scanner_env)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Scanner startup timed out; see {logs / 'version.log'}") from None
    if result.returncode:
        raise RuntimeError(f"Scanner startup failed; see {logs / 'version.log'}")
    if version != "1.187.0":
        raise RuntimeError(f"Unexpected scanner version; see {logs / 'version.log'}")
    print(json.dumps({"python": str(python), "semgrep": str(engine), "version": version,
                      "logs": str(logs), "runtime": runtime}))


if __name__ == "__main__":
    main()
