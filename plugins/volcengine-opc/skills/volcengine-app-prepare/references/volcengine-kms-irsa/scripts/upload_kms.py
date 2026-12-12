#!/usr/bin/env python3
"""Fetch one specified Ark Key in memory, create its KMS secret and verify exact equality."""
from contextlib import nullcontext
import hmac
import json
from common import CLI, Failure, Parser, State, add_cli_options, emit, entry, positive_id, secret_name
from create_apikey import confirmed_key
from kms_writer import kms_writer


def key_id_from_state(work_dir, identity):
    with State(work_dir, "key.json") as state:
        if not state.data.get("api_key_id"):
            raise Failure("KEY_ID_REQUIRED")
        if state.data.get("binding") != identity:
            raise Failure("STATE_TARGET_MISMATCH")
        return positive_id(state.data["api_key_id"])


def upload(cli, work_dir, key_id, name, project="default", approved_operation=None, writer=None, identity=None):
    identity = identity if identity is not None else cli.identity()
    key_id, name = positive_id(key_id), secret_name(name)
    binding = {**identity, "api_key_id": key_id, "secret_name": name, "project": project}
    with State(work_dir, "kms.json") as state:
        state.bind(binding)
        if approved_operation and state.data.get("confirmation_pending") != approved_operation:
            raise Failure("APPROVAL_NOT_PENDING")

        def call(action, client=None, **params):
            operation = "kms." + action
            use_approval = approved_operation == operation and state.data.get("confirmation_pending") == operation
            try:
                if client is None:
                    result = cli.native("kms", action, approved=use_approval, **params)
                else:
                    result = client.call("kms", action, identity["region"], params, approved=use_approval)
            except Failure as error:
                if error.code == "REQUIRES_CONFIRMATION":
                    state.data["confirmation_pending"] = operation
                    state.save()
                elif use_approval:
                    state.data.pop("confirmation_pending", None)
                    state.save()
                raise
            if use_approval:
                state.data.pop("confirmation_pending", None)
                state.save()
            return result
        try:
            existing = call("DescribeSecret", SecretName=name)["Result"]["Secret"]
            expected_trn = f"trn:kms:{identity['region']}:{identity['account_id']}:secrets/{name}"
            if existing.get("Trn") != expected_trn or existing.get("ProjectName") != project:
                raise Failure("KMS_SECRET_TARGET_MISMATCH")
            exists = True
        except Failure as error:
            if error.code != "NotFound":
                raise
            exists = False
        if not exists and state.data["phase"] == "kms_creation_inflight" and not state.data.get("confirmation_pending"):
            raise Failure("KMS_CREATION_OUTCOME_UNKNOWN_DO_NOT_RECREATE")
        key_metadata = confirmed_key(cli, key_id, identity)
        if not key_metadata or key_metadata.get("Status") != "Active":
            raise Failure("ARK_KEY_NOT_ACTIVE")
        # Retrieve precisely this ID; no current-profile Key export or plaintext handoff file.
        response = cli.ark(["api", "apikey.get_raw", "--params", json.dumps({"Id": key_id})])
        result = response["Result"]
        if result.get("SID") and key_metadata.get("SID") and result["SID"] != key_metadata["SID"]:
            raise Failure("ARK_KEY_SID_MISMATCH")
        key = result["ApiKey"]
        if not isinstance(key, str) or not key or "*" in key:
            raise Failure("RAW_KEY_UNAVAILABLE")
        value = json.dumps({"api_key": key, "api_key_id": key_id,
                            "base_url": "https://ark." + identity["region"] + ".volces.com/api/v3"},
                           ensure_ascii=False, separators=(",", ":"))
        if not exists:
            writer_context = nullcontext(writer) if writer is not None else kms_writer(cli, identity)
            with writer_context as client:
                state.data["phase"] = "kms_creation_inflight"
                state.save()
                try:
                    call("CreateSecret", client=client, SecretName=name, SecretType="Generic", SecretValue=value,
                         VersionName="initial", ProjectName=project,
                         Description="Managed Ark API Key")
                except Failure as error:
                    if error.code in {"REQUIRES_CONFIRMATION", "BLOCKED_BY_SAFETY_POLICY"}:
                        state.data["phase"] = "new"
                        state.save()
                    raise
                state.data["phase"] = "created"
                state.save()
        returned = call("GetSecretValue", SecretName=name)["Result"]
        stored = json.loads(returned["SecretValue"])
        canonical_stored = json.dumps(stored, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        canonical_expected = json.dumps(json.loads(value), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        if not hmac.compare_digest(canonical_expected.encode("utf-8"), canonical_stored.encode("utf-8")):
            raise Failure("EXISTING_SECRET_MISMATCH_NO_OVERWRITE")
        state.data.update(phase="verified", version_id=returned["VersionID"], kms_value_matches=True)
        state.save()
        del response, key, value, stored, returned
        return {"ok": True, "api_key_id": key_id, "secret_name": name,
                "region": identity["region"], "kms_value_matches": True, "version_id": state.data["version_id"]}


def main():
    parser = Parser(description=__doc__)
    add_cli_options(parser)
    parser.add_argument("--api-key-id", help="Exact numeric ID; omit to use this work-dir's creation metadata")
    parser.add_argument("--secret-name", required=True)
    parser.add_argument("--project", default="default")
    parser.add_argument("--approve-operation", help="One previously intercepted kms.Action, after fresh user approval")
    args = parser.parse_args()
    name = secret_name(args.secret_name)
    if not args.execute:
        emit({"mode": "plan", "operation": "upload_one_key_to_kms", "secret_name": name,
              "api_key_id": positive_id(args.api_key_id) if args.api_key_id else "creation-state",
              "region": args.region or "CLI-default", "plaintext_output": False})
        return
    cli = CLI.from_args(args)
    identity = cli.identity()
    key_id = positive_id(args.api_key_id) if args.api_key_id else key_id_from_state(args.work_dir, identity)
    emit(upload(cli, args.work_dir, key_id, name, args.project, args.approve_operation, identity=identity))


if __name__ == "__main__":
    entry(main)
