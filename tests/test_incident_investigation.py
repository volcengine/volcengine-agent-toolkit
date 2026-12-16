"""Validate incident query examples and the SourceIPAddress API contract offline."""

from __future__ import annotations

import importlib.util
import re
import shlex
import unittest
from datetime import datetime, timezone
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "plugins/volcengine-security/skills/volcengine-cloud-trail/scripts/cloud_trail.py"
SPEC = importlib.util.spec_from_file_location("cloud_trail_source_ip", SCRIPT)
CLOUD_TRAIL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLOUD_TRAIL)
NOW = datetime(2026, 11, 14, tzinfo=timezone.utc)


class SourceIPAddressTest(unittest.TestCase):
    def query_args(self, command, ip):
        return [
            "--expected-account-id", "<account-id>", "events", command,
            "--start-time", "2026-11-12T00:00:00Z",
            "--end-time", "2026-11-13T00:00:00Z",
            "--condition", f"SourceIPAddress={ip}",
            "--condition", "ReadOnly=false",
        ]

    def test_lookup_and_export_preserve_ip_with_other_conditions(self):
        for command in ("lookup", "export"):
            for ip in ("192.0.2.1", "2001:db8::1", "2001:0db8:0:0:0:0:0:1"):
                with self.subTest(command=command, ip=ip):
                    argv = self.query_args(command, ip)
                    if command == "export":
                        argv += ["--output-file", "unused.json"]
                    args = CLOUD_TRAIL.build_parser().parse_args(argv)
                    body = CLOUD_TRAIL.lookup_body(args, now=NOW)
                    self.assertEqual(body["LookupConditions"], [
                        {"LookupConditionKey": "SourceIPAddress", "LookupConditionValue": ip},
                        {"LookupConditionKey": "ReadOnly", "LookupConditionValue": "false"},
                    ])

    def test_continuation_keeps_source_ip_in_query_fingerprint(self):
        parser = CLOUD_TRAIL.build_parser()
        argv = self.query_args("lookup", "192.0.2.1")
        first = CLOUD_TRAIL.lookup_body(parser.parse_args(argv), now=NOW)
        continuation = [
            "--next-token", "synthetic-cursor",
            "--query-fingerprint", CLOUD_TRAIL.calculate_query_fingerprint(first),
        ]
        next_page = CLOUD_TRAIL.lookup_body(parser.parse_args(argv + continuation), now=NOW)
        self.assertEqual(next_page, {**first, "NextToken": "synthetic-cursor"})
        changed = self.query_args("lookup", "192.0.2.2") + continuation
        with self.assertRaises(CLOUD_TRAIL.CloudTrailError):
            CLOUD_TRAIL.lookup_body(parser.parse_args(changed), now=NOW)


class InvestigationQueryExamplesTest(unittest.TestCase):
    def test_documented_commands_build_bounded_queries_with_real_parser(self):
        reference = REPO_ROOT / (
            "plugins/volcengine-security/skills/volcengine-incident-investigation/"
            "references/query-recipes.md"
        )
        replacements = {
            "<start-rfc3339>": "2026-11-12T00:00:00Z",
            "<end-rfc3339>": "2026-11-13T00:00:00Z",
        }
        examples = re.findall(r"^python3 scripts/cloud_trail\.py (.+)$", reference.read_text(), re.M)
        self.assertTrue(examples, "No query examples found")
        for example in examples:
            with self.subTest(command=example):
                for placeholder, value in replacements.items():
                    example = example.replace(placeholder, value)
                args = CLOUD_TRAIL.build_parser().parse_args(shlex.split(example))
                body = CLOUD_TRAIL.lookup_body(args, now=NOW)
                self.assertEqual(args.expected_account_id, "<account-id>")
                self.assertEqual((args.group, args.event_command), ("events", "lookup"))
                self.assertTrue(args.fetch_all)
                self.assertTrue(args.raw)
                self.assertLess(body["StartTime"], body["EndTime"])
                self.assertTrue(body["LookupConditions"])


if __name__ == "__main__":
    unittest.main()
