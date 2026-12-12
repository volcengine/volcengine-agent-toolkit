from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC_PATH = REPO_ROOT / "scripts" / "sync_plugins.py"
SPEC = importlib.util.spec_from_file_location("sync_plugins", SYNC_PATH)
assert SPEC and SPEC.loader
SYNC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SYNC)


class RuleSkillBundlingTest(unittest.TestCase):
    def check(self, rule_skills: tuple[str, ...]) -> list[str]:
        catalog = json.loads(SYNC.CATALOG_PATH.read_text(encoding="utf-8"))
        mismatches: list[str] = []
        with mock.patch.object(SYNC, "RULE_SKILLS", rule_skills):
            SYNC.sync_core_skill_tree(catalog, True, mismatches)
        return mismatches

    def test_current_rule_skills_are_synced(self) -> None:
        self.assertEqual(self.check(SYNC.RULE_SKILLS), [])

    def test_dropping_a_rule_skill_reports_link_and_stale_copy(self) -> None:
        kept = tuple(name for name in SYNC.RULE_SKILLS if name != "volcengine-troubleshooting")
        mismatches = self.check(kept)
        self.assertTrue(any("volcengine-troubleshooting/SKILL.md must not link" in m for m in mismatches))
        self.assertTrue(any("volcengine-troubleshooting/references/agent-rules.md is stale" in m for m in mismatches))

    def test_adding_a_rule_skill_reports_missing_link_and_copy(self) -> None:
        mismatches = self.check(SYNC.RULE_SKILLS + ("volcengine-feedback",))
        self.assertTrue(any("volcengine-feedback/SKILL.md must link" in m for m in mismatches))
        self.assertTrue(any("volcengine-feedback/references/agent-rules.md is not synced" in m for m in mismatches))

    def test_unknown_rule_skill_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.check(("volcengine-not-a-core-skill",))


def add_bytecode_cache(tree: Path) -> None:
    """Leave behind what importing scripts/tool.py writes next to it."""
    cache = tree / "scripts/__pycache__"
    cache.mkdir()
    (cache / "tool.cpython-312.pyc").write_bytes(b"bytecode")
    (tree / "scripts/tool.pyc").write_bytes(b"bytecode")


class CoreSyncTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "skills/core/volcengine-example"
        (self.source / "scripts").mkdir(parents=True)
        (self.source / "SKILL.md").write_text(
            "---\nname: volcengine-example\ndescription: Example core skill\n---\n# Example\n"
        )
        (self.source / "scripts/tool.py").write_text("print('ok')\n")
        (self.root / "plugins/volcengine-core").mkdir(parents=True)
        self.target = self.root / "plugins/volcengine-core/skills/volcengine-example"
        self.catalog = {"plugins": [
            {"name": "volcengine-core", "default": True, "skills": [
                {"name": "volcengine-example", "path": "skills/core/volcengine-example"}
            ]},
        ]}
        patches = mock.patch.multiple(
            SYNC, REPO_ROOT=self.root, PLUGINS_ROOT=self.root / "plugins", RULE_SKILLS=()
        )
        patches.start()
        self.addCleanup(patches.stop)

    def sync(self, check: bool = False) -> list[str]:
        mismatches: list[str] = []
        SYNC.sync_core_skill_tree(self.catalog, check, mismatches)
        return mismatches

    def test_bytecode_caches_are_neither_copied_nor_reported(self) -> None:
        self.sync()
        add_bytecode_cache(self.source)
        self.assertEqual(self.sync(check=True), [])
        add_bytecode_cache(self.target)
        self.assertEqual(self.sync(check=True), [])
        self.sync()
        self.assertTrue((self.target / "scripts/tool.py").is_file())
        self.assertFalse((self.target / "scripts/__pycache__").exists())
        self.assertFalse((self.target / "scripts/tool.pyc").exists())
        self.assertTrue((self.source / "scripts/__pycache__").is_dir())

    def test_check_still_reports_a_changed_script(self) -> None:
        self.sync()
        add_bytecode_cache(self.source)
        (self.source / "scripts/tool.py").write_text("print('changed')\n")
        self.assertTrue(self.sync(check=True))


class SyncCatalogSafetyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = json.loads(SYNC.CATALOG_PATH.read_text(encoding="utf-8"))

    def assert_rejected(self, catalog: dict) -> None:
        with self.assertRaises(ValueError):
            SYNC.validate_catalog(catalog)

    def test_current_catalog_is_safe(self) -> None:
        SYNC.validate_catalog(self.catalog)

    def test_plugin_path_traversal_is_rejected(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"][1]["name"] = "foo/../volcengine-skills"
        self.assert_rejected(catalog)

    def test_plugin_without_required_prefix_is_rejected(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"][1]["name"] = "storage"
        self.assert_rejected(catalog)

    def test_skill_path_traversal_is_rejected(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"][1]["skills"][0]["name"] = "../../escaped"
        self.assert_rejected(catalog)

    def test_source_path_traversal_is_rejected(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"][1]["skills"][0]["path"] = "skills/../README.md"
        self.assert_rejected(catalog)

    def test_optional_skill_must_be_owned_by_its_plugin(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"][1]["skills"][0]["path"] = "skills/core/volcengine-tosutil"
        self.assert_rejected(catalog)

    def test_core_skill_must_live_in_core(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"][0]["skills"][0]["path"] = (
            "plugins/volcengine-core/skills/volcengine-cli"
        )
        self.assert_rejected(catalog)

    def test_plugin_mcp_config_is_pinned_for_codex_and_cursor_only(self) -> None:
        outputs = SYNC.generated_json(self.catalog, "0.0.0")
        for plugin in self.catalog["plugins"]:
            root = SYNC.PLUGINS_ROOT / plugin["name"]
            has_mcp = (root / ".mcp.json").is_file()
            expected = {
                ".codex-plugin": "./.codex-plugin/mcp.json" if has_mcp else None,
                ".cursor-plugin": "./.mcp.json" if has_mcp else None,
            }
            with self.subTest(plugin=plugin["name"]):
                for host, path in expected.items():
                    manifest = outputs[root / host / "plugin.json"]
                    self.assertEqual(manifest.get("mcpServers"), path)
                claude = outputs[root / ".claude-plugin" / "plugin.json"]
                self.assertNotIn("mcpServers", claude)
                self.assertEqual(root / SYNC.CODEX_MCP_CONFIG in outputs, has_mcp)
        core = SYNC.PLUGINS_ROOT / "volcengine-core"
        self.assertEqual(
            outputs[core / ".codex-plugin" / "plugin.json"]["mcpServers"],
            "./.codex-plugin/mcp.json",
        )

    def test_only_volcengine_core_may_be_default(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"][0]["default"] = False
        catalog["plugins"][1]["default"] = True
        self.assert_rejected(catalog)

    def test_duplicate_plugin_is_rejected(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["plugins"].append(copy.deepcopy(catalog["plugins"][1]))
        self.assert_rejected(catalog)

    def test_output_outside_repository_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SYNC.ensure_safe_output(REPO_ROOT.parent / "outside-volcengine-sync.json")

    def test_marketplace_only_plugin_must_stay_out_of_catalog(self) -> None:
        name = self.catalog["plugins"][1]["name"]
        exempt = SYNC.MARKETPLACE_ONLY_PLUGINS | {name}
        with mock.patch.object(SYNC, "MARKETPLACE_ONLY_PLUGINS", exempt):
            with self.assertRaisesRegex(ValueError, "must stay out of the catalog"):
                SYNC.validate_catalog(self.catalog)

    def test_marketplace_only_plugin_directory_is_not_a_catalog_mismatch(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        removed = catalog["plugins"].pop(1)["name"]
        self.assert_rejected(catalog)
        exempt = SYNC.MARKETPLACE_ONLY_PLUGINS | {removed}
        with mock.patch.object(SYNC, "MARKETPLACE_ONLY_PLUGINS", exempt):
            SYNC.validate_catalog(catalog)


class MarketplaceOnlyPluginSyncTest(unittest.TestCase):
    """A plugin kept out of the catalog keeps its marketplace entries and files."""

    MARKETPLACES = (
        ".agents/plugins/marketplace.json",
        ".claude-plugin/marketplace.json",
        ".cursor-plugin/marketplace.json",
    )

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.exempt = self.root / "plugins/volcengine-example-standalone"
        for name in ("volcengine-core", "volcengine-storage"):
            (self.root / "plugins" / name).mkdir(parents=True)
        (self.exempt / ".codex-plugin").mkdir(parents=True)
        self.exempt_manifest = self.exempt / ".codex-plugin/plugin.json"
        self.exempt_manifest.write_text('{"name": "hand-written"}\n')
        self.exempt_mcp = self.exempt / SYNC.CODEX_MCP_CONFIG
        self.exempt_mcp.write_text('{"mcpServers": {}}\n')
        self.entry = {
            "name": "volcengine-example-standalone",
            "source": "./plugins/volcengine-example-standalone",
            "description": "kept as written",
            "version": "0.1.0",
        }
        for relative in self.MARKETPLACES:
            path = self.root / relative
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"plugins": [
                {"name": "volcengine-retired", "source": "./plugins/volcengine-retired"},
                self.entry,
                self.entry,
            ]}))
        self.catalog = {"marketplace": "volcengine-skills", "plugins": [
            {
                "name": name,
                "display_name": name,
                "short_description": name,
                "description": name,
                "domain_en": "Core",
                "default_prompts": [],
                "skills": [],
            }
            for name in ("volcengine-core", "volcengine-storage")
        ]}
        patches = mock.patch.multiple(
            SYNC,
            REPO_ROOT=self.root,
            PLUGINS_ROOT=self.root / "plugins",
            MARKETPLACE_ONLY_PLUGINS=frozenset({"volcengine-example-standalone"}),
        )
        patches.start()
        self.addCleanup(patches.stop)

    def marketplace_names(self) -> dict[str, list[str]]:
        outputs = SYNC.marketplace_manifests(self.catalog, "0.0.0")
        return {
            relative: [entry["name"] for entry in outputs[self.root / relative]["plugins"]]
            for relative in self.MARKETPLACES
        }

    def test_keeps_existing_entry_once_after_catalog_entries(self) -> None:
        expected = ["volcengine-core", "volcengine-storage", "volcengine-example-standalone"]
        for relative, names in self.marketplace_names().items():
            with self.subTest(marketplace=relative):
                self.assertEqual(names, expected)
        outputs = SYNC.marketplace_manifests(self.catalog, "0.0.0")
        codex = outputs[self.root / self.MARKETPLACES[0]]["plugins"]
        self.assertEqual(codex[-1], self.entry)

    def test_drops_entry_once_plugin_directory_is_gone(self) -> None:
        shutil.rmtree(self.exempt)
        for relative, names in self.marketplace_names().items():
            with self.subTest(marketplace=relative):
                self.assertEqual(names, ["volcengine-core", "volcengine-storage"])

    def test_sync_neither_generates_nor_removes_its_files(self) -> None:
        mismatches: list[str] = []
        outputs = SYNC.generated_json(self.catalog, "0.0.0")
        self.assertFalse(any(self.exempt in path.parents for path in outputs))
        SYNC.sync_json_files(outputs, False, mismatches)
        SYNC.sync_stale_mcp_files(outputs, False, mismatches)
        self.assertEqual(mismatches, [])
        self.assertEqual(self.exempt_manifest.read_text(), '{"name": "hand-written"}\n')
        self.assertTrue(self.exempt_mcp.is_file())
        outputs = SYNC.generated_json(self.catalog, "0.0.0")
        SYNC.sync_json_files(outputs, True, mismatches)
        self.assertEqual(mismatches, [])


VE_URL = "https://ve.mcp.volcbiz.com/mcp?mode=confirm"
ARK_URL = "https://ark.mcp.volcbiz.com/mcp"


def mcp_config(**server) -> dict:
    return {"mcpServers": {"volcengine-ark-mcp": {"type": "http", "url": ARK_URL, **server}}}


class McpConfigSyncTest(unittest.TestCase):
    """The repository's real plugin MCP configuration and its generated forms."""

    def setUp(self) -> None:
        self.catalog = json.loads(SYNC.CATALOG_PATH.read_text(encoding="utf-8"))
        self.outputs = SYNC.generated_json(self.catalog, "0.0.0")
        self.core = SYNC.PLUGINS_ROOT / "volcengine-core"

    def test_core_source_uses_only_fields_every_host_shares(self) -> None:
        config = json.loads((self.core / SYNC.MCP_CONFIG).read_text(encoding="utf-8"))
        self.assertEqual(
            config,
            {
                "mcpServers": {
                    "volcengine": {"type": "http", "url": VE_URL},
                    "volcengine-ark-mcp": {
                        "type": "http",
                        "url": ARK_URL,
                        "headers": {"X-Api-Key": "${ARK_API_KEY}"},
                    },
                }
            },
        )

    def test_codex_reads_both_servers_from_the_generated_file(self) -> None:
        self.assertEqual(
            self.outputs[self.core / SYNC.CODEX_MCP_CONFIG],
            {
                "mcpServers": {
                    # No headers: Codex signs in to this server with OAuth.
                    "volcengine": {"url": VE_URL},
                    "volcengine-ark-mcp": {
                        "url": ARK_URL,
                        "env_http_headers": {"X-Api-Key": "ARK_API_KEY"},
                    },
                }
            },
        )

    def test_cursor_reads_the_source_and_offers_the_key_as_optional(self) -> None:
        cursor = self.outputs[self.core / ".cursor-plugin" / "plugin.json"]
        self.assertEqual(cursor["mcpServers"], "./.mcp.json")
        self.assertEqual(
            cursor["variables"]["properties"],
            {"ARK_API_KEY": SYNC.MCP_VARIABLES["ARK_API_KEY"]},
        )
        # The OAuth server must stay usable in Cursor without an Ark key.
        self.assertNotIn("required", cursor["variables"])


class McpConfigConversionTest(unittest.TestCase):
    def codex(self, **server) -> dict:
        config = mcp_config(**server)
        SYNC.validate_mcp_config(config)
        return SYNC.codex_mcp_config(config)["mcpServers"]["volcengine-ark-mcp"]

    def assert_rejected(self, config) -> None:
        with self.assertRaises(ValueError):
            SYNC.validate_mcp_config(config)

    def test_bearer_placeholder_becomes_codex_bearer_token(self) -> None:
        self.assertEqual(
            self.codex(headers={"Authorization": "Bearer ${ARK_API_KEY}"}),
            {"url": ARK_URL, "bearer_token_env_var": "ARK_API_KEY"},
        )

    def test_literal_header_reaches_codex(self) -> None:
        self.assertEqual(
            self.codex(headers={"X-Mode": "read", "X-Api-Key": "${ARK_API_KEY}"}),
            {
                "url": ARK_URL,
                "http_headers": {"X-Mode": "read"},
                "env_http_headers": {"X-Api-Key": "ARK_API_KEY"},
            },
        )

    def test_literal_credentials_are_rejected(self) -> None:
        for header in (
            "X-Api-Key", "Authorization", "X-Auth-Token", "X-Ark-Key", "X-Signature"
        ):
            with self.subTest(header=header):
                self.assert_rejected(mcp_config(headers={header: "sk-pasted-secret"}))

    def test_placeholders_codex_cannot_express_are_rejected(self) -> None:
        for headers in (
            {"X-Api-Key": "${ARK_API_KEY:-}"},
            {"X-Api-Key": "key-${ARK_API_KEY}"},
            {"X-Api-Key": "Bearer ${ARK_API_KEY}"},
            {"X-Api-Key": "${UNDECLARED_KEY}"},
        ):
            with self.subTest(headers=headers):
                self.assert_rejected(mcp_config(headers=headers))
        self.assert_rejected(
            {"mcpServers": {"volcengine-ark-mcp": {"url": "https://${HOST}/mcp"}}}
        )

    def test_malformed_configs_raise_value_error(self) -> None:
        for config in (
            None,
            "volcengine-zz",
            {},
            {"mcpServers": None},
            {"mcpServers": "volcengine-zz"},
            {"mcpServers": {}},
            {"mcpServers": {"volcengine-ark-mcp": None}},
            {"mcpServers": {"Volcengine Ark": {"url": ARK_URL}}},
            mcp_config(headers=None),
            mcp_config(headers={"X-Api-Key": 123}),
            mcp_config(env_http_headers={"X-Api-Key": "ARK_API_KEY"}),
            mcp_config(type="stdio"),
            # Claude Code drops a server that has a url but no type.
            {"mcpServers": {"volcengine-ark-mcp": {"url": ARK_URL}}},
            {"mcpServers": {"volcengine-ark-mcp": {"command": "server"}}},
        ):
            with self.subTest(config=config):
                self.assert_rejected(config)


class McpFixtureSyncTest(unittest.TestCase):
    """Generated MCP files in a temporary repository with and without a source."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.with_mcp = self.root / "plugins/volcengine-core"
        self.without_mcp = self.root / "plugins/volcengine-storage"
        for plugin in (self.with_mcp, self.without_mcp):
            plugin.mkdir(parents=True)
        (self.with_mcp / ".mcp.json").write_text(
            json.dumps(mcp_config(headers={"X-Api-Key": "${ARK_API_KEY}"}))
        )
        self.catalog = {"marketplace": "volcengine-skills", "plugins": [
            {
                "name": name,
                "display_name": name,
                "short_description": name,
                "description": name,
                "domain_en": "Core",
                "default_prompts": [],
                "skills": [],
            }
            for name in ("volcengine-core", "volcengine-storage")
        ]}
        patches = mock.patch.multiple(
            SYNC, REPO_ROOT=self.root, PLUGINS_ROOT=self.root / "plugins"
        )
        patches.start()
        self.addCleanup(patches.stop)

    def sync(self, check: bool = False) -> list[str]:
        mismatches: list[str] = []
        outputs = SYNC.generated_json(self.catalog, "0.0.0")
        SYNC.sync_json_files(outputs, check, mismatches)
        SYNC.sync_stale_mcp_files(outputs, check, mismatches)
        return mismatches

    def test_plugin_without_mcp_config_gets_no_mcp_fields(self) -> None:
        outputs = SYNC.generated_json(self.catalog, "0.0.0")
        for host in (".codex-plugin", ".cursor-plugin", ".claude-plugin"):
            manifest = outputs[self.without_mcp / host / "plugin.json"]
            self.assertNotIn("mcpServers", manifest)
            self.assertNotIn("variables", manifest)
        self.assertNotIn(self.without_mcp / SYNC.CODEX_MCP_CONFIG, outputs)
        self.assertIn(self.with_mcp / SYNC.CODEX_MCP_CONFIG, outputs)

    def test_removed_source_leaves_no_generated_mcp_files(self) -> None:
        self.assertEqual(self.sync(), [])
        self.assertTrue((self.with_mcp / SYNC.CODEX_MCP_CONFIG).is_file())
        (self.with_mcp / ".mcp.json").unlink()
        stale = self.sync(check=True)
        self.assertEqual(len([m for m in stale if "stale generated MCP file" in m]), 1)
        self.assertTrue((self.with_mcp / SYNC.CODEX_MCP_CONFIG).is_file())
        self.sync()
        self.assertFalse((self.with_mcp / SYNC.CODEX_MCP_CONFIG).exists())
        self.assertEqual(self.sync(check=True), [])

    def test_malformed_source_fails_generation_with_value_error(self) -> None:
        (self.with_mcp / ".mcp.json").write_text('{"mcpServers": null}')
        with self.assertRaises(ValueError):
            SYNC.generated_json(self.catalog, "0.0.0")
        (self.with_mcp / ".mcp.json").write_text("{not json")
        with self.assertRaises(ValueError) as raised:
            SYNC.generated_json(self.catalog, "0.0.0")
        self.assertIn("plugins/volcengine-core/.mcp.json", str(raised.exception))


class SpecializedSyncTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "skills/core").mkdir(parents=True)
        self.source = self.root / "plugins/volcengine-database/skills/volcengine-db-example"
        (self.source / "references").mkdir(parents=True)
        self.source_skill = (
            "---\n"
            "name: volcengine-db-example\n"
            "description: Example database skill\n"
            "---\n"
            "# Database\n"
        )
        self.source_from_path = (
            "plugins/volcengine-database/skills/volcengine-db-example/SKILL.md"
        )
        (self.source / "SKILL.md").write_text(self.source_skill)
        (self.source / "references/usage.md").write_text("Database usage\n")
        (self.source / "run.sh").write_text("#!/bin/sh\nexit 0\n")
        (self.source / "run.sh").chmod(0o755)
        self.target = self.root / "skills/specialized/database/volcengine-db-example"
        self.catalog = {"plugins": [
            {"name": "volcengine-core", "default": True, "skills": []},
            {"name": "volcengine-database", "default": False, "skills": [
                {"name": "volcengine-db-example", "path": self.source.relative_to(self.root).as_posix()}
            ]},
        ]}
        patches = mock.patch.multiple(SYNC, REPO_ROOT=self.root, PLUGINS_ROOT=self.root / "plugins")
        patches.start()
        self.addCleanup(patches.stop)

    def sync(self, check: bool = False) -> list[str]:
        mismatches = []
        SYNC.sync_specialized_skill_tree(self.catalog, check, mismatches)
        return mismatches

    def test_copies_complete_skill_and_preserves_sources_and_executable_mode(self) -> None:
        before = SYNC.tree_hashes(self.source)
        self.assertEqual(self.sync(), [])
        self.assertEqual(SYNC.tree_hashes(self.source), before)
        expected = SYNC.generated_copy_hashes(self.source, self.source_from_path)
        self.assertEqual(SYNC.tree_hashes(self.target), expected)
        generated = (self.target / "SKILL.md").read_text()
        self.assertIn(f"metadata:\n  x-generated-from: {self.source_from_path}\n", generated)
        self.assertIn('  x-generated: "true"\n', generated)
        self.assertEqual((self.target / "run.sh").stat().st_mode & 0o777, 0o755)
        self.assertFalse((self.root / "skills/specialized/core").exists())
        self.assertEqual(self.sync(check=True), [])

    def test_check_detects_missing_stale_and_extra_files_without_writing(self) -> None:
        self.assertTrue(self.sync(check=True))
        self.assertFalse(self.target.exists())
        self.sync()
        (self.target / "SKILL.md").write_text("stale\n")
        (self.target / "references/usage.md").unlink()
        (self.target / "extra.md").write_text("extra\n")
        (self.root / "skills/specialized/wrong-category").mkdir()
        before = SYNC.tree_hashes(self.root)
        mismatches = "\n".join(self.sync(check=True))
        for expected in ("SKILL.md", "usage.md", "extra.md", "categories"):
            self.assertIn(expected, mismatches)
        self.assertEqual(SYNC.tree_hashes(self.root), before)
        self.sync()
        self.assertEqual(self.sync(check=True), [])
        self.assertFalse((self.root / "skills/specialized/wrong-category").exists())

    def test_source_update_and_removal_propagate_without_changing_source(self) -> None:
        self.sync()
        (self.source / "references/usage.md").unlink()
        (self.source / "SKILL.md").write_text(
            "---\n"
            "name: volcengine-db-example\n"
            "description: Example database skill\n"
            "---\n"
            "Updated database\n"
        )
        self.assertTrue(self.sync(check=True))
        self.sync()
        self.assertFalse((self.target / "references/usage.md").exists())
        generated = (self.target / "SKILL.md").read_text()
        self.assertIn("Updated database", generated)
        self.assertIn(f"x-generated-from: {self.source_from_path}", generated)
        self.catalog["plugins"][1]["skills"] = []
        self.sync()
        self.assertFalse(self.target.exists())
        self.assertTrue((self.source / "SKILL.md").is_file())

    def test_bytecode_caches_are_neither_copied_nor_reported(self) -> None:
        (self.source / "scripts").mkdir()
        (self.source / "scripts/tool.py").write_text("print('ok')\n")
        self.sync()
        add_bytecode_cache(self.source)
        self.assertEqual(self.sync(check=True), [])
        add_bytecode_cache(self.target)
        self.assertEqual(self.sync(check=True), [])
        self.sync()
        self.assertTrue((self.target / "scripts/tool.py").is_file())
        self.assertFalse((self.target / "scripts/__pycache__").exists())
        self.assertFalse((self.target / "scripts/tool.pyc").exists())
        self.assertTrue((self.source / "scripts/__pycache__").is_dir())

    def test_rejects_symlink_destinations_and_ancestors_without_touching_source(self) -> None:
        for nested in (False, True):
            with self.subTest(nested=nested):
                destination = self.root / "skills/specialized"
                if nested:
                    destination.mkdir()
                    link = destination / "database"
                else:
                    link = destination
                link.symlink_to(self.source, target_is_directory=True)
                for check in (False, True):
                    with self.assertRaises(ValueError):
                        self.sync(check)
                self.assertEqual((self.source / "SKILL.md").read_text(), self.source_skill)
                link.unlink()
                if nested:
                    destination.rmdir()
        (self.root / "skills/core").rmdir()
        (self.root / "skills").rmdir()
        (self.root / "skills").symlink_to(self.root / "plugins", target_is_directory=True)
        with self.assertRaises(ValueError):
            self.sync()

    def test_rejects_foreign_sources_and_source_symlinks(self) -> None:
        record = self.catalog["plugins"][1]["skills"][0]
        original = record["path"]
        record["path"] = "skills/core/volcengine-db-example"
        with self.assertRaises(ValueError):
            self.sync()
        record["path"] = original
        (self.source / "references/linked.md").symlink_to(self.source / "SKILL.md")
        with self.assertRaises(ValueError):
            self.sync()
        self.assertFalse(self.target.exists())

    def test_category_mapping_rejects_traversal_and_core(self) -> None:
        for plugin, skill in (("volcengine-../database", "volcengine-db-example"),
                              ("volcengine-core", "volcengine-cli"),
                              ("volcengine-database", "../volcengine-db-example")):
            with self.subTest(plugin=plugin, skill=skill), self.assertRaises(ValueError):
                SYNC.specialized_skill_path(plugin, skill)


class DocumentationSyncTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / "README.md"
        self.path.write_text(
            "Introduction\n<!-- BEGIN GENERATED: skills -->\nstale\n"
            "<!-- END GENERATED: skills -->\nInstallation\n"
        )
        patch = mock.patch.object(SYNC, "REPO_ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def test_repairs_catalog_section_preserving_handwritten_content(self) -> None:
        sections = {self.path: {"skills": "updated skill catalog"}}
        before = self.path.read_text()
        mismatches = []
        SYNC.sync_document_sections(sections, True, mismatches)
        self.assertTrue(mismatches)
        self.assertEqual(self.path.read_text(), before)
        SYNC.sync_document_sections(sections, False, [])
        self.assertEqual(self.path.read_text(), before.replace("stale", "updated skill catalog"))
        mismatches = []
        SYNC.sync_document_sections(sections, True, mismatches)
        self.assertEqual(mismatches, [])

    def test_missing_duplicate_or_reversed_markers_do_not_overwrite_document(self) -> None:
        for text in ("no markers", "<!-- BEGIN GENERATED: skills -->\n" * 2,
                     "<!-- END GENERATED: skills --><!-- BEGIN GENERATED: skills -->"):
            with self.subTest(text=text):
                self.path.write_text(text)
                with self.assertRaises(ValueError):
                    SYNC.sync_document_sections({self.path: {"skills": "new"}}, False, [])
                self.assertEqual(self.path.read_text(), text)

    def test_catalog_change_updates_both_languages_and_host_lists(self) -> None:
        catalog = json.loads(SYNC.CATALOG_PATH.read_text())
        before = SYNC.generated_document_sections(catalog)
        skill = catalog["plugins"][2]["skills"][0]
        skill["summary"] = "New English summary"
        skill["summary_zh"] = "新的中文说明"
        after = SYNC.generated_document_sections(catalog)
        self.assertNotEqual(before, after)
        chinese = after[self.root / "README.md"]["skill-catalog"]
        self.assertIn("新的中文说明", chinese)
        self.assertIn(
            "./plugins/volcengine-database/skills/volcengine-db-supabase/SKILL.md",
            chinese,
        )
        self.assertNotIn("./skills/specialized/", chinese)
        for name in ("README_en.md", "GEMINI.md", ".cursor/rules/volcengine-skills.mdc"):
            self.assertIn("New English summary", after[self.root / name]["skill-catalog"])


if __name__ == "__main__":
    unittest.main()
