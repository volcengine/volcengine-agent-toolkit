from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "validate_codex_plugin_layout", REPO_ROOT / "scripts/validate_codex_plugin_layout.py"
)
assert SPEC and SPEC.loader
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


class McpServerNamesTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = self.root / "plugins/volcengine-core/.mcp.json"
        self.config.parent.mkdir(parents=True)
        patch = mock.patch.multiple(VALIDATOR, REPO_ROOT=self.root, errors=[])
        patch.start()
        self.addCleanup(patch.stop)

    def names(self, content: str) -> set[str]:
        self.config.write_text(content)
        return VALIDATOR.mcp_server_names({"volcengine-core"})

    def test_declared_servers_are_allowed_names(self) -> None:
        config = {"mcpServers": {"volcengine-ark-mcp": {"url": "https://example.com/mcp"}}}
        self.assertEqual(self.names(json.dumps(config)), {"volcengine-ark-mcp"})
        self.assertEqual(VALIDATOR.errors, [])

    def test_malformed_configs_report_errors_without_crashing(self) -> None:
        for content in ('{"mcpServers": null}', '{"mcpServers": "volcengine-zz"}', '"x"', "{"):
            with self.subTest(content=content):
                VALIDATOR.errors.clear()
                self.assertEqual(self.names(content), set())
                self.assertTrue(VALIDATOR.errors)

    def test_plugin_without_mcp_config_adds_no_names(self) -> None:
        self.assertEqual(VALIDATOR.mcp_server_names({"volcengine-core"}), set())
        self.assertEqual(VALIDATOR.errors, [])

    def test_repository_readmes_may_name_the_bundled_servers(self) -> None:
        with mock.patch.object(VALIDATOR, "REPO_ROOT", REPO_ROOT):
            names = VALIDATOR.mcp_server_names({"volcengine-core"})
        self.assertEqual(names, {"volcengine", "volcengine-ark-mcp"})


if __name__ == "__main__":
    unittest.main()
