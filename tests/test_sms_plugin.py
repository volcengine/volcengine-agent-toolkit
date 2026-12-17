"""Check both SMS install modes offline, without credentials or a message send."""

import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/volcengine-sms"


class SmsPluginTest(unittest.TestCase):
    def test_optional_plugin_registers_the_same_remote_server(self):
        for config in (".mcp.json", ".codex-plugin/mcp.json"):
            with self.subTest(config=config):
                servers = json.loads((PLUGIN / config).read_text())["mcpServers"]
                self.assertEqual(set(servers), {"volcengine-sms"})
                self.assertEqual(servers["volcengine-sms"]["url"], "https://sms.mcp.volcbiz.com/mcp")
                self.assertLessEqual(set(servers["volcengine-sms"]), {"type", "url"})

    def test_standalone_skill_loads_the_production_package(self):
        skill = ROOT / "skills/specialized/sms/volcengine-sms"
        self.assertFalse((skill / ".mcp.json").exists())
        result = subprocess.run(
            [sys.executable, "-E", "-B", "scripts/sms_cli.py", "runtime-info"],
            cwd=skill, capture_output=True, check=True, text=True, timeout=15,
        )
        runtime = json.loads(result.stdout)["result"]
        self.assertEqual(runtime["environment"], "prod")
        self.assertEqual(runtime["api_endpoint"], "https://sms.volcengineapi.com")
        self.assertEqual(runtime["headers"], {})
