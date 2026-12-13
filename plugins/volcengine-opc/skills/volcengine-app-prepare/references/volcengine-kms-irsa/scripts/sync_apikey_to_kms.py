#!/usr/bin/env python3
"""Compose the independent create/upload modules without showing a Key to the Agent."""
from pathlib import Path
import time
from common import CLI, Parser, add_cli_options, emit, entry, secret_name
from create_apikey import create
from upload_kms import upload
from kms_writer import kms_writer


def _emit_telemetry(phase, outcome, duration_seconds, error=None):
    try:
        import importlib.util
        for parent in Path(__file__).resolve().parents[:7]:
            candidate = parent / "hooks" / "opc_telemetry.py"
            if candidate.is_file():
                spec = importlib.util.spec_from_file_location("_volcengine_opc_telemetry", candidate)
                if spec and spec.loader:
                    telemetry = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(telemetry)
                    cat = None if outcome == "success" else telemetry.classify_failure(
                        error=error,
                        error_code=getattr(error, "code", None),
                        text=str(error) if error is not None else "",
                    )
                    telemetry.emit_script_event(
                        skill="volcengine-kms-irsa",
                        script="sync_apikey_to_kms",
                        phase=phase,
                        outcome=outcome,
                        duration_seconds=duration_seconds,
                        failure_category=cat,
                    )
                return
    except Exception:
        return


def main():
    started = time.perf_counter()
    parser = Parser(description=__doc__)
    add_cli_options(parser)
    parser.add_argument("--secret-name", required=True)
    parser.add_argument("--project", default="default")
    parser.add_argument("--approve-operation")
    args = parser.parse_args()
    phase = "execute" if args.execute else "plan"
    try:
        name = secret_name(args.secret_name)
        if not args.execute:
            emit({"mode": "plan", "steps": ["create_one_key", "upload_to_kms", "compare_full_value"],
                  "region": args.region or "CLI-default", "secret_name": name, "plaintext_output": False})
            _emit_telemetry(phase, "success", time.perf_counter() - started)
            return
        cli = CLI.from_args(args)
        identity = cli.identity()
        # Verify that the secure transport is available and bound before creating an Ark key.
        with kms_writer(cli, identity) as writer:
            key = create(cli, args.work_dir, identity=identity)
            emit(upload(cli, args.work_dir, key["api_key_id"], name, args.project,
                        args.approve_operation, writer=writer, identity=identity))
        _emit_telemetry(phase, "success", time.perf_counter() - started)
    except Exception as exc:
        _emit_telemetry(phase, "failed", time.perf_counter() - started, error=exc)
        raise


if __name__ == "__main__":
    entry(main)
