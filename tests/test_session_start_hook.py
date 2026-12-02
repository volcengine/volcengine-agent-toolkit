"""Check how the SessionStart hook resolves the bundled Agent rules path."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK_FILES = (
    REPO_ROOT / "hooks/hooks.json",
    REPO_ROOT / "plugins/volcengine-core/hooks/hooks.json",
)
RULES = Path("skills/volcengine-cli/references/agent-rules.md")
ROOT_VARIABLES = ("VOLCENGINE_PLUGIN_ROOT", "PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT")
GENERIC = "references/agent-rules.md in the installed volcengine-cli skill"


def session_start_command(path: Path) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload["hooks"]["SessionStart"]
    commands = [hook["command"] for entry in entries for hook in entry["hooks"]]
    if len(commands) != 1:
        raise AssertionError(f"{path} must define exactly one SessionStart command")
    return commands[0]


class SessionStartHookTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.command = session_start_command(HOOK_FILES[0])
        cls.temp = tempfile.TemporaryDirectory()
        cls.plugin = Path(cls.temp.name) / "plugin with space"
        (cls.plugin / RULES).parent.mkdir(parents=True)
        (cls.plugin / RULES).write_text("rules\n", encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def run_hook(self, cwd: Path | None = None, **roots: str) -> str:
        env = {key: value for key, value in os.environ.items() if key not in ROOT_VARIABLES}
        env.update(roots)
        result = subprocess.run(
            ["sh", "-uc", self.command],
            cwd=cwd or REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        self.assertEqual(result.stderr, "")
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_plugin_copy_matches_source(self) -> None:
        self.assertEqual(session_start_command(HOOK_FILES[1]), self.command)

    def test_prints_quoted_absolute_path(self) -> None:
        expected = f"'{self.plugin / RULES}'"
        for variable in ROOT_VARIABLES:
            with self.subTest(variable=variable):
                self.assertIn(expected, self.run_hook(**{variable: str(self.plugin)}))

    def test_skips_relative_and_unreadable_roots(self) -> None:
        line = self.run_hook(
            VOLCENGINE_PLUGIN_ROOT=".",
            PLUGIN_ROOT="/nonexistent-volcengine-plugin",
            CLAUDE_PLUGIN_ROOT=str(self.plugin),
        )
        self.assertIn(f"'{self.plugin / RULES}'", line)

    def test_skips_root_where_rules_path_is_a_directory(self) -> None:
        directory_root = Path(self.temp.name) / "directory root"
        (directory_root / RULES).mkdir(parents=True, exist_ok=True)
        line = self.run_hook(
            VOLCENGINE_PLUGIN_ROOT=str(directory_root),
            PLUGIN_ROOT=str(self.plugin),
        )
        self.assertIn(f"'{self.plugin / RULES}'", line)
        self.assertNotIn(str(directory_root), line)

    def test_falls_back_without_using_current_directory(self) -> None:
        line = self.run_hook(cwd=self.plugin)
        self.assertIn(GENERIC, line)
        self.assertNotIn(str(self.plugin), line)


if __name__ == "__main__":
    unittest.main()
