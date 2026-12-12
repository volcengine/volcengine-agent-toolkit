from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
from argparse import Namespace
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (
    REPO_ROOT
    / "plugins"
    / "volcengine-opc"
    / "skills"
    / "volcengine-app-ops"
    / "scripts"
    / "bootstrap_veops.py"
)
SPEC = importlib.util.spec_from_file_location("bootstrap_veops", SCRIPT)
assert SPEC and SPEC.loader
BOOTSTRAP = importlib.util.module_from_spec(SPEC)
sys.modules["bootstrap_veops"] = BOOTSTRAP
SPEC.loader.exec_module(BOOTSTRAP)


class BootstrapVeopsTest(unittest.TestCase):
    def test_default_release_source_and_install_guide_are_production(self) -> None:
        self.assertEqual(
            BOOTSTRAP.TOS_BASE,
            "https://veops-cli.tos-cn-beijing.volces.com/public",
        )
        self.assertEqual(
            BOOTSTRAP.INSTALL_GUIDE_URL,
            "https://veops-cli.tos-cn-beijing.volces.com/public/install.md",
        )

    def test_manifest_url_accepts_same_origin_absolute_and_relative_values(self) -> None:
        base = "https://veops-cli.tos-cn-beijing.volces.com/public"
        expected = f"{base}/releases/v0.7.0/manifest.json"
        self.assertEqual(
            BOOTSTRAP.resolve_manifest_url("releases/v0.7.0/manifest.json", base),
            expected,
        )
        self.assertEqual(BOOTSTRAP.resolve_manifest_url(expected, base), expected)

    def test_release_urls_reject_non_https_and_foreign_origins(self) -> None:
        with self.assertRaisesRegex(ValueError, "must use HTTPS"):
            BOOTSTRAP.resolve_manifest_url(
                "releases/v0.7.0/manifest.json",
                "http://example.com/public",
            )
        for resolver, value in (
            (
                BOOTSTRAP.resolve_manifest_url,
                "https://example.com/releases/v0.7.0/manifest.json",
            ),
            (
                BOOTSTRAP.resolve_artifact_url,
                "https://example.com/releases/v0.7.0/veops-cli",
            ),
            (
                BOOTSTRAP.resolve_skill_file_url,
                "https://example.com/releases/v0.7.0/skills/veops-cli/SKILL.md",
            ),
        ):
            with self.subTest(resolver=resolver.__name__):
                with self.assertRaisesRegex(ValueError, "configured TOS origin"):
                    resolver(value, BOOTSTRAP.TOS_BASE)

    def test_load_manifest_uses_latest_pointer_then_versioned_manifest(self) -> None:
        latest_url = f"{BOOTSTRAP.TOS_BASE}/latest.json"
        manifest_url = f"{BOOTSTRAP.TOS_BASE}/releases/v0.7.0/manifest.json"
        payloads = {
            latest_url: json.dumps({"manifest_url": manifest_url}).encode(),
            manifest_url: json.dumps({"version": "v0.7.0"}).encode(),
        }
        with mock.patch.object(
            BOOTSTRAP,
            "fetch_bytes",
            side_effect=lambda url: payloads[url],
        ) as fetch:
            manifest = BOOTSTRAP.load_manifest(BOOTSTRAP.TOS_BASE)
        self.assertEqual(manifest["version"], "v0.7.0")
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [latest_url, manifest_url])

    def test_load_manifest_rejects_missing_manifest_pointer(self) -> None:
        with mock.patch.object(BOOTSTRAP, "fetch_bytes", return_value=b"{}"):
            with self.assertRaisesRegex(ValueError, "missing manifest_url"):
                BOOTSTRAP.load_manifest(BOOTSTRAP.TOS_BASE)

    def test_detect_asset_key_maps_supported_platforms(self) -> None:
        cases = [
            ("Darwin", "arm64", "darwin-arm64"),
            ("Linux", "x86_64", "linux-amd64"),
            ("Linux", "aarch64", "linux-arm64"),
        ]
        for system, machine, expected in cases:
            with (
                self.subTest(system=system, machine=machine),
                mock.patch.object(BOOTSTRAP.platform, "system", return_value=system),
                mock.patch.object(BOOTSTRAP.platform, "machine", return_value=machine),
            ):
                self.assertEqual(BOOTSTRAP.detect_asset_key(), expected)

    def test_checksum_mismatch_preserves_existing_binary(self) -> None:
        downloaded = b"new binary"
        manifest = {
            "version": "v0.7.0",
            "artifacts": {
                "darwin-arm64": {
                    "url": f"{BOOTSTRAP.TOS_BASE}/releases/v0.7.0/veops-cli-darwin-arm64",
                    "sha256": hashlib.sha256(b"different binary").hexdigest(),
                }
            },
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            bindir = Path(temp_dir)
            destination = bindir / "veops-cli"
            destination.write_bytes(b"existing binary")
            args = Namespace(tos_base=BOOTSTRAP.TOS_BASE, bindir=bindir)
            with (
                mock.patch.object(BOOTSTRAP, "detect_asset_key", return_value="darwin-arm64"),
                mock.patch.object(BOOTSTRAP, "fetch_bytes", return_value=downloaded),
                self.assertRaisesRegex(RuntimeError, "SHA256 mismatch"),
            ):
                BOOTSTRAP.cmd_install_cli(args, manifest=manifest)
            self.assertEqual(destination.read_bytes(), b"existing binary")

    def test_validate_manifest_skills_prefers_skills_array_over_legacy_skill(self) -> None:
        skill_data = b"---\nname: dashboard\n---\n"
        manifest = {
            "skill": {"name": "legacy", "files": []},
            "skills": [
                {
                    "name": "dashboard",
                    "files": [
                        {
                            "path": "SKILL.md",
                            "url": f"{BOOTSTRAP.TOS_BASE}/releases/v0.7.0/skills/dashboard/SKILL.md",
                            "sha256": hashlib.sha256(skill_data).hexdigest(),
                        }
                    ],
                }
            ],
        }
        packages = BOOTSTRAP.validate_manifest_skills(manifest, BOOTSTRAP.TOS_BASE)
        self.assertEqual([name for name, _ in packages], ["dashboard"])

    def test_manifest_skill_name_default_applies_only_to_legacy_field(self) -> None:
        skill_file = {
            "path": "SKILL.md",
            "url": f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/SKILL.md",
            "sha256": hashlib.sha256(b"skill").hexdigest(),
        }
        with self.assertRaisesRegex(ValueError, "Invalid or duplicate skill name"):
            BOOTSTRAP.validate_manifest_skills(
                {"skills": [{"files": [skill_file]}]},
                BOOTSTRAP.TOS_BASE,
            )

        packages = BOOTSTRAP.validate_manifest_skills(
            {"skill": {"files": [skill_file]}},
            BOOTSTRAP.TOS_BASE,
        )
        self.assertEqual([name for name, _ in packages], ["veops-cli"])

    def test_validate_manifest_skills_rejects_unsafe_paths_and_duplicate_names(self) -> None:
        digest = hashlib.sha256(b"x").hexdigest()
        for unsafe in ("../SKILL.md", "/SKILL.md", "dir\\SKILL.md", "dir//SKILL.md"):
            manifest = {
                "skills": [
                    {
                        "name": "veops-cli",
                        "files": [
                            {
                                "path": unsafe,
                                "url": f"{BOOTSTRAP.TOS_BASE}/file",
                                "sha256": digest,
                            }
                        ],
                    }
                ]
            }
            with self.subTest(path=unsafe):
                with self.assertRaisesRegex(ValueError, "Invalid file path"):
                    BOOTSTRAP.validate_manifest_skills(manifest, BOOTSTRAP.TOS_BASE)

        valid_file = {
            "path": "SKILL.md",
            "url": f"{BOOTSTRAP.TOS_BASE}/skills/vmp/SKILL.md",
            "sha256": digest,
        }
        duplicate = {
            "skills": [
                {"name": "vmp", "files": [valid_file]},
                {"name": "vmp", "files": [valid_file]},
            ]
        }
        with self.assertRaisesRegex(ValueError, "duplicate skill name"):
            BOOTSTRAP.validate_manifest_skills(duplicate, BOOTSTRAP.TOS_BASE)

    def test_sync_skills_downloads_and_verifies_every_file_before_install(self) -> None:
        payloads = {
            f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/SKILL.md": b"veops skill",
            f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/references/usage.md": b"usage",
            f"{BOOTSTRAP.TOS_BASE}/skills/dashboard/SKILL.md": b"dashboard skill",
        }
        manifest = {
            "version": "v0.7.0",
            "published_at": "2026-12-10T14:02:38Z",
            "skills": [
                {
                    "name": "veops-cli",
                    "files": [
                        {
                            "path": "SKILL.md",
                            "url": f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/SKILL.md",
                            "sha256": hashlib.sha256(payloads[f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/SKILL.md"]).hexdigest(),
                        },
                        {
                            "path": "references/usage.md",
                            "url": f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/references/usage.md",
                            "sha256": hashlib.sha256(payloads[f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/references/usage.md"]).hexdigest(),
                        },
                    ],
                },
                {
                    "name": "dashboard",
                    "files": [
                        {
                            "path": "SKILL.md",
                            "url": f"{BOOTSTRAP.TOS_BASE}/skills/dashboard/SKILL.md",
                            "sha256": hashlib.sha256(payloads[f"{BOOTSTRAP.TOS_BASE}/skills/dashboard/SKILL.md"]).hexdigest(),
                        }
                    ],
                },
            ],
        }
        completed = Namespace(returncode=0, stdout="", stderr="")
        args = Namespace(tos_base=BOOTSTRAP.TOS_BASE, project=False)
        with (
            mock.patch.object(BOOTSTRAP, "fetch_bytes", side_effect=lambda url: payloads[url]),
            mock.patch.object(BOOTSTRAP.shutil, "which", return_value="/usr/bin/npx"),
            mock.patch.object(BOOTSTRAP.subprocess, "run", return_value=completed) as run,
        ):
            result = BOOTSTRAP.cmd_sync_skills(args, manifest=manifest)

        self.assertEqual(result["source"], "production-manifest")
        self.assertEqual(result["scope"], "global")
        self.assertEqual(result["installed"], [
            {"name": "veops-cli", "files": 2},
            {"name": "dashboard", "files": 1},
        ])
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            command = call.args[0]
            self.assertEqual(command[:4], ["npx", "-y", "skills", "add"])
            self.assertEqual(command[5:], ["-g", "-y", "--copy"])

    def test_skill_checksum_failure_prevents_any_install(self) -> None:
        manifest = {
            "skills": [
                {
                    "name": "veops-cli",
                    "files": [
                        {
                            "path": "SKILL.md",
                            "url": f"{BOOTSTRAP.TOS_BASE}/skills/veops-cli/SKILL.md",
                            "sha256": hashlib.sha256(b"expected").hexdigest(),
                        }
                    ],
                }
            ]
        }
        args = Namespace(tos_base=BOOTSTRAP.TOS_BASE, project=False)
        with (
            mock.patch.object(BOOTSTRAP.shutil, "which", return_value="/usr/bin/npx"),
            mock.patch.object(BOOTSTRAP, "fetch_bytes", return_value=b"different"),
            mock.patch.object(BOOTSTRAP.subprocess, "run") as run,
            self.assertRaisesRegex(RuntimeError, "SHA256 mismatch"),
        ):
            BOOTSTRAP.cmd_sync_skills(args, manifest=manifest)
        run.assert_not_called()

    def test_project_skill_install_omits_global_flag(self) -> None:
        package = ("veops-cli", Path("/tmp/veops-cli"), 1)
        completed = Namespace(returncode=0, stdout="", stderr="")
        with (
            mock.patch.object(BOOTSTRAP.shutil, "which", return_value="/usr/bin/npx"),
            mock.patch.object(BOOTSTRAP.subprocess, "run", return_value=completed) as run,
        ):
            BOOTSTRAP.install_staged_skills([package], project=True)
        self.assertEqual(
            run.call_args.args[0],
            ["npx", "-y", "skills", "add", "/tmp/veops-cli", "-y", "--copy"],
        )

    def test_default_check_uses_cli_doctor(self) -> None:
        version = Namespace(returncode=0, stdout="veops-cli v0.7.0\n", stderr="")
        doctor = Namespace(
            returncode=0,
            stdout=json.dumps({"data": {"credentials": "ok", "network": "ok", "skill": "ok"}}),
            stderr="",
        )
        with (
            mock.patch.object(BOOTSTRAP.shutil, "which", return_value="/usr/local/bin/veops-cli"),
            mock.patch.object(BOOTSTRAP.subprocess, "run", side_effect=[version, doctor]),
        ):
            result = BOOTSTRAP.cmd_check(Namespace())
        self.assertEqual(result["veops_cli"]["doctor"]["skill"], "ok")

    def test_bootstrap_reuses_one_manifest_for_cli_and_skills(self) -> None:
        manifest = {"version": "v0.7.0"}
        stdout = io.StringIO()
        with (
            mock.patch.object(BOOTSTRAP.sys, "argv", ["bootstrap_veops.py", "bootstrap"]),
            mock.patch.object(BOOTSTRAP, "load_manifest", return_value=manifest) as load,
            mock.patch.object(BOOTSTRAP, "cmd_install_cli", return_value={"version": "v0.7.0"}) as install,
            mock.patch.object(BOOTSTRAP, "cmd_sync_skills", return_value={"installed": []}) as sync,
            mock.patch.object(BOOTSTRAP, "cmd_check", return_value={"veops_cli": {"found": True}}),
            contextlib.redirect_stdout(stdout),
        ):
            BOOTSTRAP.main()
        load.assert_called_once_with(BOOTSTRAP.TOS_BASE)
        self.assertIs(install.call_args.kwargs["manifest"], manifest)
        self.assertIs(sync.call_args.kwargs["manifest"], manifest)
        self.assertIn("sync_skills", json.loads(stdout.getvalue()))


if __name__ == "__main__":
    unittest.main()
