from __future__ import annotations

import copy
import importlib.util
import json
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
            expected = "./.mcp.json" if (root / ".mcp.json").is_file() else None
            with self.subTest(plugin=plugin["name"]):
                for host in (".codex-plugin", ".cursor-plugin"):
                    manifest = outputs[root / host / "plugin.json"]
                    self.assertEqual(manifest.get("mcpServers"), expected)
                claude = outputs[root / ".claude-plugin" / "plugin.json"]
                self.assertNotIn("mcpServers", claude)
        core = SYNC.PLUGINS_ROOT / "volcengine-core"
        self.assertEqual(
            outputs[core / ".codex-plugin" / "plugin.json"]["mcpServers"],
            "./.mcp.json",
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
