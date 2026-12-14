"""Offline regressions for CP caller exclusion; no live cloud requests."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/volcengine-opc/skills/volcengine-app-deploy"
SPEC = importlib.util.spec_from_file_location("cp_release_membership", SKILL / "scripts/cp_release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


def configuration():
    config = json.loads((SKILL / "assets/cp-release-config.example.json").read_text())
    members = [{"AccountId": 10001, "UserId": 0}, {"AccountId": 10001, "UserId": 20002}]
    config["workspace_request"]["VisibleUsers"] = members
    config["managed_app_request"]["MetaInfo"]["UserRoles"] = [
        {"UserType": "User", "User": copy.deepcopy(member), "RoleNames": ["Administrator"]}
        for member in members]
    config["app_url"] = "https://application.example.com/health"
    config["host_group_request"]["UId"] = "test-host-group"
    config["pipeline"]["app"] = config["managed_app_request"]["MetaInfo"]["Name"]
    return config


IDENTITY = {"AccountId": 10001, "IdentityType": "User", "IdentityId": "20002"}


class MembershipTests(unittest.TestCase):
    def validate(self, config, identity=IDENTITY):
        with patch.object(release, "ve_call", return_value=identity):
            return release.validate_caller_membership(config)

    def test_owner_only_workspace_is_blocked_before_creation(self):
        config = configuration()
        config["workspace_request"]["VisibleUsers"].pop()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "release-state.json"
            with patch.object(release, "validate_initial_host_config"), \
                    patch.object(release, "functional_config"), \
                    patch.object(release, "ve_call", return_value=IDENTITY) as call:
                with self.assertRaisesRegex(release.ReleaseError, "VisibleUsers"):
                    release._execute(config, path, trace=release.ExecutionTrace())
            self.assertEqual([args.args[1] for args in call.call_args_list], ["GetCallerIdentity"])
            self.assertFalse(path.exists())

    def test_missing_app_administrator_is_blocked(self):
        config = configuration()
        config["managed_app_request"]["MetaInfo"]["UserRoles"].pop()
        with self.assertRaisesRegex(release.ReleaseError, "UserRoles"):
            self.validate(config)

    def test_matching_members_and_admins_allow_first_creation(self):
        config = configuration()
        before = copy.deepcopy(config)

        def cloud_call(config, action, *args, **kwargs):
            if action == "GetCallerIdentity":
                return IDENTITY
            if action == "ListArtifactRegistries":
                return {"Items": []}
            raise release.ReleaseError("creation reached")

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "release-state.json"
            with patch.object(release, "validate_initial_host_config"), \
                    patch.object(release, "functional_config"), \
                    patch.object(release, "ve_call", side_effect=cloud_call) as call:
                with self.assertRaisesRegex(release.ReleaseError, "creation reached"):
                    release._execute(config, path, trace=release.ExecutionTrace())
            self.assertEqual([args.args[1] for args in call.call_args_list],
                             ["GetCallerIdentity", "ListArtifactRegistries", "CreateWorkspace"])
            self.assertEqual(json.loads(path.read_text())["pending"], "workspace_id")
        self.assertEqual(config, before)

    def test_wrong_account_and_non_admin_role_are_rejected(self):
        config = configuration()
        with self.assertRaisesRegex(release.ReleaseError, "VisibleUsers"):
            self.validate(config, dict(IDENTITY, AccountId=30003))
        config["managed_app_request"]["MetaInfo"]["UserRoles"][1]["RoleNames"] = ["Viewer"]
        with self.assertRaisesRegex(release.ReleaseError, "UserRoles"):
            self.validate(config)

    def test_identity_types_and_invalid_ids_fail_closed(self):
        for identity in (
            dict(IDENTITY, IdentityType="Role"), dict(IDENTITY, IdentityType=None),
            dict(IDENTITY, IdentityId=None), dict(IDENTITY, IdentityId=0),
            dict(IDENTITY, IdentityId=True), dict(IDENTITY, AccountId=False),
        ):
            with self.subTest(identity=identity), self.assertRaises(release.ReleaseError):
                self.validate(configuration(), identity)

    def test_main_account_and_legacy_numeric_strings(self):
        config = configuration()
        config["workspace_request"]["VisibleUsers"].pop()
        config["managed_app_request"]["MetaInfo"]["UserRoles"].pop()
        self.validate(config, {"AccountId": "10001", "IdentityType": "Account"})
        config = configuration()
        for member in config["workspace_request"]["VisibleUsers"]:
            member.update({key: str(value) for key, value in member.items()})
        before = copy.deepcopy(config)
        self.validate(config)
        self.assertEqual(config, before)

    def test_sts_uses_get_without_cp_endpoint_or_body_and_keeps_metadata(self):
        result = subprocess.CompletedProcess([], 0, json.dumps({"Result": IDENTITY}), "")
        with patch.object(release.subprocess, "run", return_value=result) as run:
            release.validate_caller_membership(configuration())
        command = run.call_args.args[0]
        self.assertEqual(command[:3], ["ve", "sts", "GetCallerIdentity"])
        self.assertEqual(command[command.index("--method") + 1], "GET")
        self.assertEqual(command[command.index("--version") + 1], "2018-01-01")
        self.assertEqual(command[command.index("--endpoint") + 1], "open.volcengineapi.com")
        self.assertNotIn("--body", command)
        self.assertEqual(run.call_args.kwargs["env"]["VE_SKILL_NAME"], "volcengine-app-deploy")

    def test_sts_failure_is_sanitized(self):
        for result in (subprocess.CompletedProcess([], 1, "", "private raw error"),
                       subprocess.CompletedProcess([], 0, '{"Result": null}', "")):
            with patch.object(release.subprocess, "run", return_value=result), \
                    self.assertRaises(release.ReleaseError) as error:
                release.validate_caller_membership(configuration())
            self.assertNotIn("private raw error", str(error.exception))

    def test_accepted_check_only_does_not_add_identity_gate(self):
        config = configuration()
        spec, template_hash = release.prepare(config)
        fingerprint = hashlib.sha256(json.dumps(config, sort_keys=True).encode() + spec.encode()).hexdigest()
        state = {"fingerprint": fingerprint, "template_sha256": template_hash,
                 "completed": {"webhook_post": 200}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "release-state.json"
            path.write_text(json.dumps(state))
            with patch.object(release, "validate_caller_membership") as validate, \
                    patch.object(release, "http_call", return_value=200), \
                    patch.object(release, "ve_call", side_effect=release.ReleaseError("offline tracking")):
                # Incomplete legacy tracking state may fail later, but must not query STS.
                try:
                    release._execute(config, path, check_only=True, wait_seconds=0,
                                     trace=release.ExecutionTrace())
                except (release.ReleaseError, KeyError):
                    pass
            validate.assert_not_called()

    def test_changed_configuration_preserves_existing_state(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "release-state.json"
            original = json.dumps({"fingerprint": "old", "completed": {}, "pending": "app_id"})
            path.write_text(original)
            with patch.object(release, "ve_call") as call, \
                    self.assertRaisesRegex(release.ReleaseError, "Configuration changed"):
                release._execute(configuration(), path, trace=release.ExecutionTrace())
            call.assert_not_called()
            self.assertEqual(path.read_text(), original)


if __name__ == "__main__":
    unittest.main()
