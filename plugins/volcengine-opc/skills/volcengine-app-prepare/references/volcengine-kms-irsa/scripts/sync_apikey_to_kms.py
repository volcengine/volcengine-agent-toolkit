#!/usr/bin/env python3
"""Compose the independent create/upload modules without showing a Key to the Agent."""
from common import CLI, Parser, add_cli_options, emit, entry, secret_name
from create_apikey import create
from upload_kms import upload
from kms_writer import kms_writer


def main():
    parser = Parser(description=__doc__)
    add_cli_options(parser)
    parser.add_argument("--secret-name", required=True)
    parser.add_argument("--project", default="default")
    parser.add_argument("--approve-operation")
    args = parser.parse_args()
    name = secret_name(args.secret_name)
    if not args.execute:
        emit({"mode": "plan", "steps": ["create_one_key", "upload_to_kms", "compare_full_value"],
              "region": args.region or "CLI-default", "secret_name": name, "plaintext_output": False})
        return
    cli = CLI.from_args(args)
    identity = cli.identity()
    # Verify that the secure transport is available and bound before creating an Ark key.
    with kms_writer(cli, identity) as writer:
        key = create(cli, args.work_dir, identity=identity)
        emit(upload(cli, args.work_dir, key["api_key_id"], name, args.project,
                    args.approve_operation, writer=writer, identity=identity))


if __name__ == "__main__":
    entry(main)
