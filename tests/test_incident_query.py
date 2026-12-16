"""Test audit query evidence against mocked API responses without cloud access."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills/specialized/security/volcengine-incident-investigation/scripts/incident_query.py"
SPEC = importlib.util.spec_from_file_location("incident_query", SCRIPT)
QUERY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(QUERY)
NOW = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)


def event(time, name="CreateUser"):
    return {"EventID": time, "EventTime": time, "EventName": name, "EventSource": "iam",
            "EventDetail": json.dumps({"UserIdentity": {"Type": "AssumedRole", "AccessKeyID": "AKMOCK_LT_example"},
                                      "RequestParameters": json.dumps({"UserName": "target", "Password": "secret"}),
                                      "ResponseElements": ""})}


def identity_event(time, identity_type, user_name):
    return {"EventID": f"{identity_type}-{time}", "EventTime": time, "EventName": "CreateUser", "EventSource": "iam",
            "EventDetail": json.dumps({"UserIdentity": {"Type": identity_type, "UserName": user_name,
                                                        "AccessKeyID": "AKMOCK_LT_example"}})}


class IncidentQueryTest(unittest.TestCase):
    def args(self, *more):
        return QUERY.build_parser().parse_args(["lookup", "--expected-account-id", "123", *more])

    def test_yesterday_night_excludes_this_evening(self):
        window = QUERY.resolve_window(self.args("--period", "yesterday-night"), NOW)
        self.assertEqual(window["Start"], "2026-11-20T10:00:00Z")
        self.assertEqual(window["End"], "2026-11-21T01:00:00Z")
        self.assertEqual(window["StartTime"], int(QUERY.parse_time(window["Start"]).timestamp()))

    def test_pages_keep_window_and_filter_raw_mock_events(self):
        args = self.args("--period", "yesterday-night")
        window = QUERY.resolve_window(args, NOW)
        calls = []

        def api(service, action, body=None):
            calls.append((service, action, body))
            if action == "GetCallerIdentity":
                return {"Result": {"AccountId": 123}}
            if not body.get("NextToken"):
                return {"Result": {"Trails": [event("2026-11-20T18:30:00+08:00"), event("2026-11-21T18:05:00+08:00")], "NextToken": "page-2"}}
            return {"Result": {"Trails": [event("2026-11-21T02:00:00+08:00")], "NextToken": ""}}

        with patch.object(QUERY, "run_ve", side_effect=api):
            result = QUERY.lookup(args, window)
        self.assertTrue(result["Complete"])
        self.assertEqual(result["Count"], 2)
        self.assertEqual(result["Pages"], 2)
        self.assertEqual(calls[1][2]["StartTime"], calls[2][2]["StartTime"])
        self.assertEqual(calls[1][2]["EndTime"], calls[2][2]["EndTime"])
        detail = result["Events"][0]["EventDetail"]
        self.assertEqual(detail["UserIdentity"]["AccessKeyID"], "AKMOCK_LT_example")
        self.assertEqual(detail["RequestParameters"]["Password"], "[REDACTED]")

    def test_identity_conditions_filter_events_the_api_returns_unfiltered(self):
        args = self.args("--condition", "IdentityType=IAMUser", "--condition", "IdentityName=target")
        window = QUERY.resolve_window(args, NOW)
        trails = [identity_event("2026-11-21T11:00:00+08:00", "IAMUser", "target"),
                  identity_event("2026-11-21T11:01:00+08:00", "AssumedRole", "target"),
                  identity_event("2026-11-21T11:02:00+08:00", "IAMUser", "other")]
        with patch.object(QUERY, "run_ve", side_effect=[{"Result": {"AccountId": 123}}, {"Result": {"Trails": trails}}]):
            result = QUERY.lookup(args, window)
        self.assertEqual(result["Count"], 1)
        self.assertEqual(result["Events"][0]["EventDetail"]["UserIdentity"]["Type"], "IAMUser")
        self.assertEqual(result["Events"][0]["EventDetail"]["UserIdentity"]["UserName"], "target")

    def test_account_mismatch_stops_before_audit(self):
        with patch.object(QUERY, "run_ve", return_value={"Result": {"AccountId": 456}}) as api:
            with self.assertRaisesRegex(QUERY.QueryError, "Expected account 123"):
                QUERY.lookup(self.args(), QUERY.resolve_window(self.args(), NOW))
        self.assertEqual(api.call_count, 1)

    def test_wrong_response_field_is_failure_not_empty(self):
        with patch.object(QUERY, "run_ve", side_effect=[{"Result": {"AccountId": 123}}, {"Result": {"Events": []}}]):
            with self.assertRaisesRegex(QUERY.QueryError, "Result.Trails"):
                QUERY.lookup(self.args(), QUERY.resolve_window(self.args(), NOW))

    def test_page_limit_reports_incomplete_query(self):
        args = self.args("--max-pages", "1")
        with patch.object(QUERY, "run_ve", side_effect=[{"Result": {"AccountId": 123}}, {"Result": {"Trails": [], "NextToken": "more"}}]):
            result = QUERY.lookup(args, QUERY.resolve_window(args, NOW))
        self.assertEqual(result["Status"], "partial")
        self.assertFalse(result["Complete"])

    def test_script_process_uses_mock_ve_and_filters_event_names(self):
        with tempfile.TemporaryDirectory() as folder:
            stub = Path(folder) / "ve"
            payload = {"Result": {"Trails": [event("2026-11-20T18:30:00+08:00"),
                                               event("2026-11-20T19:30:00+08:00", "DeleteUser")], "NextToken": ""}}
            stub.write_text("#!" + sys.executable + "\nimport json,sys\n"
                            "reply = {'Result': {'AccountId': 123}} if sys.argv[2] == 'GetCallerIdentity' else " + repr(payload) + "\n"
                            "print(json.dumps(reply))\n")
            stub.chmod(0o700)
            result = subprocess.run([sys.executable, str(SCRIPT), "lookup", "--expected-account-id", "123",
                                     "--now", "2026-11-21T12:00:00Z", "--period", "yesterday-night",
                                     "--condition", "EventSource=iam", "--condition", "EventName=CreateUser"],
                                    env={**os.environ, "PATH": folder + os.pathsep + os.environ["PATH"]},
                                    capture_output=True, text=True, check=True)
            reply = json.loads(result.stdout)
            self.assertEqual(reply["Status"], "ok")
            self.assertEqual(reply["Count"], 1)
            self.assertEqual(reply["Events"][0]["EventName"], "CreateUser")

    def test_time_requires_timezone_and_seconds_are_not_accepted_as_dates(self):
        for value in ["2026-11-21T12:00:00", "1795262400000"]:
            with self.subTest(value=value), self.assertRaises(QUERY.QueryError):
                QUERY.parse_time(value)

    def test_query_outside_retention_requires_historical_source(self):
        args = self.args("--start-time", "2025-11-18T08:05:00Z")
        with self.assertRaisesRegex(QUERY.QueryError, "historical log source"):
            QUERY.resolve_window(args, NOW)


if __name__ == "__main__":
    unittest.main()
