#!/usr/bin/env python3
"""Automatically create one ordinary Ark API Key; emit only verified public metadata."""
import time
from common import CLI, Failure, Parser, State, add_cli_options, emit, entry, positive_id


def inventory(cli):
    data = cli.ark(["api", "apikey.list", "--params", '{"PageSize":100}', "--page-all", "--page-limit", "100"])["Result"]
    items = data["Items"]
    if len(items) != data["TotalCount"]:
        raise Failure("KEY_INVENTORY_INCOMPLETE")
    return items


def confirmed_key(cli, key_id, identity):
    matches = [item for item in inventory(cli) if positive_id(item["Id"]) == key_id]
    if not matches:
        return None
    if len(matches) != 1 or matches[0].get("ProjectName") != identity["ark_project"]:
        raise Failure("ARK_KEY_PROJECT_MISMATCH")
    if "AccountId" in matches[0] and str(matches[0]["AccountId"]) != identity["account_id"]:
        raise Failure("ARK_KEY_ACCOUNT_MISMATCH")
    return matches[0]


def create(cli, work_dir, identity=None):
    binding = identity if identity is not None else cli.ark_identity()
    with State(work_dir, "key.json") as state:
        state.bind(binding)
        if state.data.get("api_key_id"):
            saved = confirmed_key(cli, state.data["api_key_id"], binding)
            if not saved or saved.get("Status") != "Active":
                raise Failure("SAVED_KEY_NOT_ACTIVE_DO_NOT_RECREATE")
            if state.data.get("saved") is not True:
                raise Failure("NEW_KEY_SAVE_UNVERIFIED_DO_NOT_RECREATE")
            return {"ok": True, "api_key_id": state.data["api_key_id"], **binding,
                    "name": saved.get("Name"), "status": saved["Status"], "saved": True, "already_created": True}
        if state.data["phase"] == "creation_inflight":
            raise Failure("CREATION_OUTCOME_UNKNOWN_DO_NOT_RECREATE")
        if state.data["phase"] == "creation_rejected":
            raise Failure(state.data["error_code"])
        before = {positive_id(item["Id"]) for item in inventory(cli)}
        state.data.update(phase="creation_inflight", before_ids=sorted(before))
        state.save()
        try:
            response = cli.ark(["auth", "apikey", "create", "--yes"])
        except Failure as error:
            if error.code in {"REQUIRES_CONFIRMATION", "BLOCKED_BY_SAFETY_POLICY"}:
                state.data.update(phase="creation_rejected", error_code=error.code)
                state.save()
            raise
        # Only a numeric ID supplied by the successful creation response is authoritative.
        # A list delta alone can identify another operator's key while ours is still propagating.
        result = response.get("Result", {})
        candidates = [response.get("key_id"), response.get("api_key_id"), result.get("Id")]
        ids = {positive_id(item) for item in candidates if item is not None}
        if len(ids) != 1 or ids & before:
            raise Failure("CREATED_KEY_ID_UNVERIFIED_DO_NOT_RECREATE")
        key_id = ids.pop()
        state.data.update(api_key_id=key_id, phase="created", saved=response.get("saved") is True)
        state.data.pop("confirmation_pending", None)
        state.data.pop("before_ids", None)
        state.save()
        if response.get("created") is not True or response.get("saved") is not True:
            raise Failure("NEW_KEY_SAVE_UNVERIFIED_DO_NOT_RECREATE")
        for attempt in range(3):
            match = confirmed_key(cli, key_id, binding)
            if match and match.get("Status") == "Active":
                return {"ok": True, "api_key_id": key_id, **binding, "created": True,
                        "name": match.get("Name"), "status": match["Status"], "saved": True}
            if attempt < 2:
                time.sleep(1)
        raise Failure("NEW_KEY_NOT_ACTIVE_DO_NOT_RECREATE")


def main():
    parser = Parser(description=__doc__)
    add_cli_options(parser)
    args = parser.parse_args()
    if not args.execute:
        emit({"mode": "plan", "operation": "create_one_ark_api_key", "region": args.region or "CLI-default",
              "work_dir": args.work_dir, "plaintext_output": False})
        return
    emit(create(CLI.from_args(args), args.work_dir))


if __name__ == "__main__":
    entry(main)
