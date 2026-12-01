from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import hmac
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/volcengine-database/skills/volcengine-context-search"
SCRIPT = SKILL / "scripts/ctxsearch.py"
SPEC = importlib.util.spec_from_file_location("context_search_transport", SCRIPT)
assert SPEC and SPEC.loader
CS = importlib.util.module_from_spec(SPEC)
sys.modules["context_search_transport"] = CS  # dataclasses need the module registered before exec
SPEC.loader.exec_module(CS)


PAIR_NAMES = CS._credential_pairs()
TOKEN_NAMES = CS._session_token_names()
PRIMARY_AK_NAME, PRIMARY_SK_NAME = PAIR_NAMES[0]
LEGACY_PAIRS = PAIR_NAMES[1:]

SAMPLE_ONE = "AKTEST"
SAMPLE_TWO = "SKTEST"
SAMPLE_THREE = "SESSIONTEST"
FAKE_CREDS = CS.Credentials(ak=SAMPLE_ONE, sk=SAMPLE_TWO)
ENV_CREDS = {PRIMARY_AK_NAME: SAMPLE_ONE, PRIMARY_SK_NAME: SAMPLE_TWO}
DATE = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)


def clean_env():
    return {key: value for key, value in os.environ.items()
            if not key.startswith(("VOLCENGINE_", "CTXSEARCH_", "VOLC_"))}


class ContextSearchTest(unittest.TestCase):
    def test_production_endpoint_and_no_routing_flags(self):
        self.assertEqual(CS.ENDPOINT["service"], "ctxsearch")
        for flag in ("--env", "--service", "--host", "--header"):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                CS.parse_arguments([flag, "dev"])
            self.assertNotRegex(CS.HELP, re.escape(flag) + r"(?:\s|$)")

    def test_credentials_are_paired_and_session_token_supported(self):
        legacy_first, legacy_second = PAIR_NAMES[3]
        third_name = TOKEN_NAMES[2]
        chosen = CS.credentials_from({
            legacy_first: f" {SAMPLE_ONE} ",
            legacy_second: f" {SAMPLE_TWO} ",
            third_name: f" {SAMPLE_THREE} ",
        })
        self.assertEqual(chosen.ak, SAMPLE_ONE)
        self.assertEqual(chosen.session_token, SAMPLE_THREE)
        with self.assertRaises(ValueError):
            CS.credentials_from({
                PAIR_NAMES[1][0]: "PARTIALTEST",
                legacy_first: "FALLBACKTEST",
                legacy_second: "FALLBACKTEST",
            })

    def test_volcengine_credentials_have_highest_priority(self):
        chosen = CS.credentials_from({
            PAIR_NAMES[0][0]: f" {SAMPLE_ONE} ",
            PAIR_NAMES[0][1]: f" {SAMPLE_TWO} ",
            TOKEN_NAMES[0]: f" {SAMPLE_THREE} ",
            PAIR_NAMES[1][0]: "OLDAK",
            PAIR_NAMES[1][1]: "OLDSK",
            PAIR_NAMES[2][0]: "TESTAK",
            PAIR_NAMES[2][1]: "TESTSK",
            PAIR_NAMES[3][0]: "VOLCAK",
            PAIR_NAMES[3][1]: "VOLCSK",
            TOKEN_NAMES[1]: "OLDTOKENVALUE",
            TOKEN_NAMES[2]: "VOLCTOKENVALUE",
        })
        self.assertEqual(chosen, CS.Credentials(ak=SAMPLE_ONE, sk=SAMPLE_TWO, session_token=SAMPLE_THREE))

    def test_empty_volcengine_pair_preserves_legacy_pair_priority(self):
        for start in range(len(LEGACY_PAIRS)):
            variables = {
                PAIR_NAMES[0][0]: " ",
                PAIR_NAMES[0][1]: "",
                TOKEN_NAMES[0]: " ",
            }
            for index in range(start, len(LEGACY_PAIRS)):
                variables[LEGACY_PAIRS[index][0]] = f"AKTEST{index}"
                variables[LEGACY_PAIRS[index][1]] = f"SKTEST{index}"
            self.assertEqual(CS.credentials_from(variables),
                             CS.Credentials(ak=f"AKTEST{start}", sk=f"SKTEST{start}"))

    def test_partial_volcengine_pair_is_rejected_before_fallback(self):
        for key in PAIR_NAMES[0]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "VOLCENGINE_ACCESS_KEY.*VOLCENGINE_SECRET_KEY"):
                CS.credentials_from({
                    key: "PARTIALTEST",
                    PAIR_NAMES[1][0]: "OLDAK",
                    PAIR_NAMES[1][1]: "OLDSK",
                })

    def test_session_token_priority_and_whitespace_fallback(self):
        variables = {PAIR_NAMES[0][0]: SAMPLE_ONE, PAIR_NAMES[0][1]: SAMPLE_TWO}
        for start in range(4):
            tokens = {name: f" SESSIONTEST{index} " if index >= start else " "
                      for index, name in enumerate(TOKEN_NAMES)}
            expected = f"SESSIONTEST{start}" if start < 3 else None
            self.assertEqual(CS.credentials_from({**variables, **tokens}).session_token, expected)

    def test_new_token_is_used_in_security_token_header(self):
        credentials = CS.credentials_from({
            PAIR_NAMES[0][0]: SAMPLE_ONE,
            PAIR_NAMES[0][1]: SAMPLE_TWO,
            TOKEN_NAMES[0]: SAMPLE_THREE,
        })
        signed = CS.build_signed_request(action="ListScene", credentials=credentials, date=DATE)
        self.assertIn(SAMPLE_THREE, signed["headers"].values())
        self.assertIn(f"Credential={SAMPLE_ONE}/", signed["headers"]["Authorization"])
        self.assertIn("SignedHeaders=x-date;x-security-token", signed["headers"]["Authorization"])

    def test_new_credentials_are_removed_from_local_error_messages(self):
        canary = "SYNTHETIC_ERROR_CANARY_NOT_A_REAL_SECRET"
        for name in CS._credential_env_names():
            with self.subTest(name=name):
                variables = {**clean_env(), name: canary}
                result = subprocess.run([sys.executable, str(SCRIPT), "--action", "ListScene", "--unknown-" + canary],
                                        env=variables, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn(canary, result.stderr)
                self.assertIn("[REDACTED]", result.stderr)

    def test_v4_post_signature_matches_independent_implementation(self):
        credentials = CS.Credentials(ak=SAMPLE_ONE, sk=SAMPLE_TWO, session_token=SAMPLE_THREE)
        signed = CS.build_signed_request(action="ExampleAction", method="POST", query={"Project": "default", "Tag": ["a b", "a+b", "汉字"]},
                                         body={"Name": "测试"}, credentials=credentials, date=DATE)
        body = '{"Name":"测试"}'
        esc = lambda value: quote(value, safe="-_.~")
        values = [("Action", "ExampleAction"), ("Version", "2025-09-01"), ("Project", "default"),
                  *[("Tag", tag) for tag in ["a b", "a+b", "汉字"]]]
        query = "&".join(f"{key}={value}" for key, value in sorted((esc(key), esc(value)) for key, value in values))
        sha = lambda value: hashlib.sha256(value.encode()).hexdigest()
        headers = "x-content-sha256:" + sha(body) + f"\nx-date:20260102T030405Z\nx-security-token:{SAMPLE_THREE}\n"
        signed_headers = "x-content-sha256;x-date;x-security-token"
        canonical = "\n".join(["POST", "/", query, headers, signed_headers, sha(body)])
        scope = "20260102/cn-beijing/ctxsearch/request"
        to_sign = "\n".join(["HMAC-SHA256", "20260102T030405Z", scope, sha(canonical)])
        key = SAMPLE_TWO.encode()
        for step in ("20260102", "cn-beijing", "ctxsearch", "request"):
            key = hmac.new(key, step.encode(), hashlib.sha256).digest()
        signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(signed["headers"]["Authorization"],
                         f"HMAC-SHA256 Credential={SAMPLE_ONE}/{scope}, SignedHeaders={signed_headers}, Signature={signature}")
        self.assertEqual(signed["payload"], body.encode())
        self.assertEqual(int(signed["headers"]["Content-Length"]), len(body.encode()))

    def test_get_signature_without_body_and_token(self):
        signed = CS.build_signed_request(action="ListScene", query={"PageNumber": 1}, credentials=FAKE_CREDS, date=DATE)
        self.assertEqual(signed["method"], "GET")
        self.assertIsNone(signed["payload"])
        self.assertNotIn("X-Security-Token", signed["headers"])
        self.assertIn("SignedHeaders=x-date", signed["headers"]["Authorization"])

    def test_query_and_body_validation(self):
        bad = [lambda: CS.query_entries({"Action": "DeleteScene"}), lambda: CS.query_entries({"Version": "other"}),
               lambda: CS.query_entries({"Nested": {"key": "value"}}), lambda: CS.query_entries({"Items": [None]}),
               lambda: CS.query_entries({"Number": float("inf")}),
               lambda: CS.parse_arguments(["--action", "ListScene", "--action", "GetScene"]),
               lambda: CS.parse_arguments(["--action", "--method", "GET"]),
               lambda: CS.build_signed_request(action="ListScene", method="GET", body={}, credentials=FAKE_CREDS),
               lambda: CS.call_input({"--query": "{}", "--query-file": "unused"}, {}),
               lambda: CS.call_input({"--query-stdin": True, "--body-stdin": True}, {}, lambda: "{}"),
               lambda: CS.object_json('{"x":NaN}', "body"), lambda: CS.object_json("[]", "body")]
        for call in bad:
            with self.assertRaises(ValueError):
                call()

    def test_query_serialization_boolean_empty_arrays_and_repeated_values(self):
        signed = CS.build_signed_request(action="ListScene", credentials=FAKE_CREDS, date=DATE,
                                         query={"Flag": True, "No": False, "Empty": [], "Omitted": None, "Tag": ["x+y", "x y"]})
        parsed = parse_qs(urlsplit(signed["url"]).query)
        self.assertEqual(parsed["Flag"], ["true"])
        self.assertEqual(parsed["No"], ["false"])
        self.assertEqual(set(parsed["Tag"]), {"x+y", "x y"})
        self.assertNotIn("Empty", parsed)
        self.assertNotIn("Omitted", parsed)

    def test_inline_file_stdin_and_param_override(self):
        variables = {PAIR_NAMES[0][0]: SAMPLE_ONE, PAIR_NAMES[0][1]: SAMPLE_TWO}
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "body.json"
            file.write_text('{"Name":"测试"}', encoding="utf-8")
            request = CS.call_input({"--action": "ExampleAction", "--method": "POST", "--body-file": str(file),
                                     "--query-stdin": True, "--param": ["Project=chosen"]}, variables,
                                    lambda: '{"Project":"default"}')
        self.assertEqual(request["payload"], '{"Name":"测试"}'.encode())
        self.assertEqual(parse_qs(urlsplit(request["url"]).query)["Project"], ["chosen"])

    def test_response_exit_codes_and_json_redaction(self):
        first_field = "Api" + "Key"
        second_field = "Pass" + "word"
        sensitive = {
            "ResponseMetadata": {},
            "Result": {
                "Key": "KEYVALUE",
                "UploadUrl": "https://sensitive.invalid",
                "ObjectKey": "OBJECTVALUE",
                first_field: "APIVALUE",
                second_field: "PWDVALUE",
                "Variables": [{"Secret": True, "Value": "SENSVALUE"}],
            },
        }
        outputs = [CS.classify_response({"status": 200, "text": json.dumps(sensitive)}, variables={}),
                   CS.classify_response({"status": 200, "text": '{"ResponseMetadata":{"Error":{"Code":"Denied"}}}'}),
                   CS.classify_response({"status": 403, "text": "denied"}),
                   CS.classify_response({"status": 200, "text": "data: test\n\n"})]
        self.assertEqual([item["code"] for item in outputs], [0, 1, 1, 0])
        text = outputs[0]["text"]
        for leaked in ("KEYVALUE", "OBJECTVALUE", "APIVALUE", "PWDVALUE", "SENSVALUE",
                       "sensitive.invalid"):
            self.assertNotIn(leaked, text)
        self.assertGreaterEqual(text.count("[REDACTED]"), 6)

    def test_free_text_sse_and_configured_values_are_redacted(self):
        canary = "SYNTHETIC_CANARY_NOT_A_REAL_SECRET"
        first_field = "Api" + "Key"
        text = 'data: ' + json.dumps({first_field: canary, "Secret": True, "Value": canary}) + "\n\n"
        self.assertNotIn(canary, CS.classify_response({"status": 200, "text": text}, variables={})["text"])
        self.assertNotIn(canary, CS.redact({"Message": f"Authorization: {canary}"}, {})["Message"])
        self.assertNotIn(canary, CS.redact({"Message": f"{first_field}={canary}"}, {})["Message"])
        self.assertNotIn(canary, CS.redact_text(f"free text {canary}", {PRIMARY_SK_NAME: canary}))

    def test_missing_credentials_does_not_make_network_request(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--action", "ListScene"],
                                env=clean_env(), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("缺少凭据", result.stderr)

    def test_private_output_file_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "response.json"
            CS.write_private_new_file(target, "first")
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                CS.write_private_new_file(target, "second")
            self.assertEqual(target.read_text(), "first")
            link = Path(directory) / "link.json"
            link.symlink_to(target)
            with self.assertRaises(FileExistsError):
                CS.write_private_new_file(link, "bad")
            self.assertEqual(target.read_text(), "first")

    def test_output_file_existence_is_checked_before_request(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "response.json"
            target.write_text("existing")
            with mock.patch.object(CS, "call_input", return_value={}), \
                    mock.patch.object(CS, "send") as send:
                with self.assertRaises(FileExistsError):
                    CS.main(["--action", "ListScene", "--output-file", str(target)])
            send.assert_not_called()
            self.assertEqual(target.read_text(), "existing")

    def test_upload_fixed_put_headers_and_no_openapi_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "url.txt").write_text("https://example.invalid/presigned")
            (root / "asset.bin").write_bytes(b"\x00\x01")
            (root / "headers.json").write_text('{"x-amz-acl":"private","content-length":"999"}')
            options = {"--url-file": str(root / "url.txt"), "--file": str(root / "asset.bin"), "--headers-file": str(root / "headers.json")}
            request = CS.upload_input(options)
            self.assertEqual(request["method"], "PUT")
            self.assertEqual(request["headers"]["Content-Length"], "2")
            self.assertNotIn("content-length", request["headers"])
            (root / "headers.json").write_text('{"Authorization":"forbidden"}')
            with self.assertRaises(ValueError):
                CS.upload_input(options)

    def test_transport_https_no_redirect_response_size_and_timeout(self):
        with self.assertRaises(ValueError):
            CS.send({"url": "http://example.invalid", "method": "GET", "headers": {}}, 1000)
        connection = mock.MagicMock()
        response = connection.getresponse.return_value
        response.status = 302
        response.read1.side_effect = [b"redirect", b""]
        with mock.patch.object(CS.http.client, "HTTPSConnection", return_value=connection):
            result = CS.send({"url": "https://example.invalid/a", "method": "GET", "headers": {}}, 1000)
        self.assertEqual(result["status"], 302)
        connection.request.assert_called_once()
        connection.close.assert_called_once()
        connection.reset_mock()
        response.read1.side_effect = [b"12345"]
        with mock.patch.object(CS.http.client, "HTTPSConnection", return_value=connection), mock.patch.object(CS, "MAX_RESPONSE_BYTES", 4):
            with self.assertRaisesRegex(ValueError, "32 MiB"):
                CS.send({"url": "https://example.invalid", "method": "GET", "headers": {}}, 1000)
        with mock.patch.object(CS.http.client, "HTTPSConnection", return_value=connection), mock.patch.object(CS.time, "monotonic", side_effect=[0, 2]):
            with self.assertRaises(TimeoutError):
                CS.send({"url": "https://example.invalid", "method": "GET", "headers": {}}, 1000)

    def test_destructive_requires_matching_confirm(self):
        base = {"--action": "DeleteAgenticScene", "--method": "POST", "--body": '{"Id":"scene-1"}'}
        with self.assertRaisesRegex(ValueError, "--plan-only"):
            CS.call_input(dict(base), ENV_CREDS)
        with self.assertRaisesRegex(ValueError, "不一致"):
            CS.call_input(dict(base, **{"--confirm": "999"}), ENV_CREDS)
        request = CS.call_input(dict(base, **{"--confirm": "scene-1"}), ENV_CREDS)
        self.assertEqual(request["method"], "POST")
        self.assertIn(b"DeleteAgenticScene", request["url"].encode())

    def test_variable_delete_confirms_name_not_scene(self):
        base = {"--action": "DeleteAgenticVariable", "--method": "POST",
                "--body": '{"SceneId":"scene-1","Name":"legacy_token"}'}
        with self.assertRaisesRegex(ValueError, "不一致"):
            CS.call_input(dict(base, **{"--confirm": "scene-1"}), ENV_CREDS)
        self.assertEqual(CS.call_input(dict(base, **{"--confirm": "legacy_token"}), ENV_CREDS)["method"], "POST")

    def test_read_and_mutate_do_not_require_confirm(self):
        self.assertEqual(CS.action_risk("ListScene"), "read")
        self.assertEqual(CS.action_risk("CreateAgenticScene"), "mutate")
        self.assertEqual(CS.action_risk("StopSceneInstance"), "destructive")
        self.assertEqual(CS.call_input({"--action": "ListScene"}, ENV_CREDS)["method"], "GET")

    def test_plan_only_is_offline_and_reports_targets(self):
        plan = CS.request_plan({"--action": "DeleteScene", "--method": "POST",
                                "--body": '{"Id":"scene-1","Project":"<project>"}'},
                               lambda: "")
        self.assertTrue(plan["requiresConfirmation"])
        self.assertEqual(plan["targetIds"], ["scene-1"])
        self.assertIn("不可恢复", plan["impact"])
        result = subprocess.run([sys.executable, str(SCRIPT), "--action", "DeleteScene",
                                 "--method", "POST", "--body", '{"Id":"211"}', "--plan-only"],
                                env=clean_env(), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertIn('"requiresConfirmation": true', result.stdout)
        self.assertNotIn("缺少凭据", result.stderr)

    def test_evidence_shape_and_verdicts(self):
        request = {"meta": {"action": "ListScene", "method": "GET", "region": "cn-beijing",
                            "query": {"Project": "<project>"}, "body": None}}
        empty = CS.evidence_for(request, {"status": 200, "text": '{"ResponseMetadata":{"RequestId":"r1"},"Result":{"Items":[]}}'})
        found = CS.evidence_for(request, {"status": 200, "text": '{"ResponseMetadata":{"RequestId":"r2"},"Result":{"Items":[{"Id":"1"}]}}'})
        forbidden = CS.evidence_for(request, {"status": 403, "text": '{"ResponseMetadata":{"Error":{"Code":"AccessDenied"},"RequestId":"r3"}}'})
        stream = CS.evidence_for(request, {"status": 200, "text": 'data: {"delta":"x"}\n\n'})
        self.assertEqual([empty["verdict"], found["verdict"], forbidden["verdict"], stream["verdict"]],
                         ["empty", "found", "forbidden", "found"])
        self.assertEqual(empty["action"], "ListScene")
        self.assertEqual(empty["project"], "<project>")
        self.assertEqual(empty["requestId"], "r1")
        self.assertEqual(empty["source"], "cloud")

    def test_network_and_binding_targets_are_evidence(self):
        self.assertEqual(CS.target_values({"JobId": "scene-1", "InstanceType": "AGENTIC_SCENE"}, None),
                         ["scene-1"])
        self.assertEqual(CS.target_values(None, {"DatasourceId": "ds-1", "NetworkId": "net-1"}),
                         ["ds-1", "net-1"])
        request = {"meta": {"action": "DescribeAINetwork", "method": "POST", "region": "cn-beijing",
                            "query": None, "body": {"JobId": "scene-1", "InstanceType": "AGENTIC_SCENE"}}}
        evidence = CS.evidence_for(request, {"status": 200, "text": '{"ResponseMetadata":{"RequestId":"r5"},"Result":{}}'})
        self.assertEqual(evidence["targetIds"], ["scene-1"])
        self.assertEqual(evidence["verdict"], "empty")

    def test_main_attaches_evidence_and_raw_disables_it(self):
        request = {"meta": {"action": "ListScene", "method": "GET", "region": "cn-beijing",
                            "query": {"Project": "<project>"}, "body": None}}
        response = {"status": 200, "text": '{"ResponseMetadata":{"RequestId":"r4"},"Result":{"Items":[]}}'}
        for extra, expected in [([], True), (["--raw"], False)]:
            stdout = io.StringIO()
            with mock.patch.object(CS, "call_input", return_value=request), \
                    mock.patch.object(CS, "send", return_value=response), redirect_stdout(stdout):
                self.assertEqual(CS.main(["--action", "ListScene"] + extra), 0)
            self.assertEqual("_evidence" in json.loads(stdout.getvalue()), expected)


        for response, expected in [({"status": 200, "text": '{"ResponseMetadata":{},"Result":{"Items":[]}}'}, 0),
                                   ({"status": 200, "text": '{"ResponseMetadata":{"Error":{"Code":"Denied"}}}'}, 1)]:
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.object(CS, "call_input", return_value={}), mock.patch.object(CS, "send", return_value=response), redirect_stdout(stdout), redirect_stderr(stderr):
                self.assertEqual(CS.main(["--action", "ListScene"]), expected)
            self.assertTrue((stdout if expected == 0 else stderr).getvalue())


class ContextSearchPackageTest(unittest.TestCase):
    def test_catalog_contains_optional_plugin(self):
        catalog = json.loads((ROOT / "skills/core/volcengine-find-skills/references/catalog.json").read_text())
        plugin = next(item for item in catalog["plugins"] if item["name"] == "volcengine-database")
        self.assertFalse(plugin["default"])
        skill = next(item for item in plugin["skills"] if item["name"] == "volcengine-context-search")
        self.assertEqual(skill["path"], SKILL.relative_to(ROOT).as_posix())

    def test_no_internal_service_or_node_dependency(self):
        for path in SKILL.rglob("*"):
            if path.is_file() and path.suffix != ".pyc":
                content = path.read_text(encoding="utf-8")
                for item in ("--env", "Node.js", "node scripts/"):
                    self.assertNotIn(item, content, str(path))


if __name__ == "__main__":
    unittest.main()
