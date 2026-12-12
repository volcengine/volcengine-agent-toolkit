from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALIDATOR = load("validate_codex_plugin_layout")
SYNC = load("sync_plugins")
STANDALONE = "volcengine-example-standalone"


class SharedListTest(unittest.TestCase):
    def test_validator_and_sync_exempt_the_same_plugins(self) -> None:
        self.assertEqual(VALIDATOR.MARKETPLACE_ONLY_PLUGINS, SYNC.MARKETPLACE_ONLY_PLUGINS)


class MarketplaceOnlyFixture(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name in ("volcengine-core", STANDALONE):
            (self.root / "plugins" / name).mkdir(parents=True)
        patch = mock.patch.multiple(
            VALIDATOR,
            REPO_ROOT=self.root,
            errors=[],
            MARKETPLACE_ONLY_PLUGINS=frozenset({STANDALONE}),
        )
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class InstallSafeLinksTest(MarketplaceOnlyFixture):
    PAGE = f"plugins/{STANDALONE}/skills/volcengine-a/references/page.md"

    def test_links_between_its_own_skills_are_install_safe(self) -> None:
        page = self.write(self.PAGE, "[Cost](../../volcengine-b/SKILL.md)\n")
        self.assertEqual(VALIDATOR.install_unsafe_links(page), [])

    def test_links_leaving_the_plugin_are_still_reported(self) -> None:
        page = self.write(
            self.PAGE, "[Network](../../../../volcengine-network/skills/x/SKILL.md)\n"
        )
        self.assertEqual(
            VALIDATOR.install_unsafe_links(page), ["../../../../volcengine-network"]
        )

    def test_catalogued_plugins_keep_the_original_rule(self) -> None:
        page = self.write(
            "plugins/volcengine-core/skills/volcengine-a/references/page.md",
            "[Other](../../volcengine-b/SKILL.md)\n",
        )
        self.assertEqual(VALIDATOR.install_unsafe_links(page), ["../../volcengine-b"])


class MarketplaceNamesTest(MarketplaceOnlyFixture):
    def write_marketplaces(self, names: list[str]) -> None:
        codex = [
            {
                "name": name,
                "source": {"source": "local", "path": f"./plugins/{name}"},
                "policy": {
                    "installation": "INSTALLED_BY_DEFAULT"
                    if name == VALIDATOR.CORE_PLUGIN
                    else "AVAILABLE",
                    "authentication": "ON_INSTALL",
                },
                "category": "Cloud",
            }
            for name in names
        ]
        hosted = [{"name": name, "source": f"./plugins/{name}"} for name in names]
        self.write(".agents/plugins/marketplace.json", json.dumps({"plugins": codex}))
        self.write(".claude-plugin/marketplace.json", json.dumps({"plugins": hosted}))
        self.write(".cursor-plugin/marketplace.json", json.dumps({"plugins": hosted}))

    def test_present_plugin_listed_in_every_marketplace_passes(self) -> None:
        self.write_marketplaces([VALIDATOR.CORE_PLUGIN, STANDALONE])
        VALIDATOR.validate_marketplaces({VALIDATOR.CORE_PLUGIN: {}})
        self.assertEqual(VALIDATOR.errors, [])

    def test_present_plugin_missing_from_marketplaces_is_reported(self) -> None:
        self.write_marketplaces([VALIDATOR.CORE_PLUGIN])
        VALIDATOR.validate_marketplaces({VALIDATOR.CORE_PLUGIN: {}})
        self.assertEqual(len(VALIDATOR.errors), 3)
        self.assertTrue(all("names differ from catalog" in e for e in VALIDATOR.errors))

    def test_unknown_uncatalogued_plugin_is_reported_without_crashing(self) -> None:
        self.write_marketplaces([VALIDATOR.CORE_PLUGIN, STANDALONE, "volcengine-unknown"])
        VALIDATOR.validate_marketplaces({VALIDATOR.CORE_PLUGIN: {}})
        self.assertEqual(len(VALIDATOR.errors), 3)


if __name__ == "__main__":
    unittest.main()
