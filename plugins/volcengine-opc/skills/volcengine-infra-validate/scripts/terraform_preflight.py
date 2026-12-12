"""Create a saved plan with a sanitized summary, or verify its approved digest."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def terraform(directory, *args):
    result = subprocess.run(
        ["terraform", *args], cwd=directory, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise ValueError(f"terraform {args[0]} failed (exit {result.returncode}); inspect locally")
    return result.stdout


def digest(path):
    with path.open("rb") as stream:
        checksum = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    plan = modes.add_parser("plan", help="Run in an already initialized Terraform directory")
    plan.add_argument("--directory", required=True, type=Path)
    plan.add_argument("--output-parent", required=True, type=Path)
    plan.add_argument("--var-file", type=Path, action="append", default=[])
    check = modes.add_parser("check", help="Compare a saved plan to an independently recorded digest")
    check.add_argument("--plan", required=True, type=Path)
    check.add_argument("--sha256", required=True)
    args = parser.parse_args()
    if args.mode == "check":
        if digest(args.plan) != args.sha256.lower():
            raise ValueError("Saved plan differs from reviewed digest")
        print("Saved plan digest matches")
        return

    # A fresh private directory avoids overwriting a prior reviewed plan on retries.
    run_dir = Path(tempfile.mkdtemp(prefix="opc-plan-", dir=args.output_parent.resolve()))
    path = run_dir / "plan.bin"
    try:
        terraform(args.directory, "fmt", "-check", "-recursive")
        terraform(args.directory, "validate", "-no-color")
        workspace = terraform(args.directory, "workspace", "show").decode().strip()
        variables = [f"-var-file={p.resolve()}" for p in args.var_file]
        terraform(args.directory, "plan", "-input=false", "-no-color", f"-out={path}", *variables)
        changes = json.loads(terraform(args.directory, "show", "-json", str(path)))
        counts = Counter("/".join(r["change"]["actions"]) for r in changes.get("resource_changes", []))
        summary = {"plan": str(path), "sha256": digest(path), "workspace": workspace,
                   "resource_actions": dict(counts)}
        print(json.dumps(summary, ensure_ascii=False))
    except BaseException:
        path.unlink(missing_ok=True)
        run_dir.rmdir()
        raise


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
