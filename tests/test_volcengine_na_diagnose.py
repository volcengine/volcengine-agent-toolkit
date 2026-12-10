"""Offline checks for the Network Advisor path analysis helper."""

import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock


SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / "plugins" / "volcengine-network" / "skills" / "volcengine-na-diagnose" / "scripts"
)
with mock.patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import na_path_analysis
    import na_path_analysis_cli


PATH_ARGS = [
    "--source-type", "ECS", "--source-id", "i-source", "--source-ip", "192.0.2.2",
    "--target-type", "PrivateIP", "--target-id", "192.0.2.3",
    "--protocol", "TCP", "--target-port", "443", "--region", "cn-beijing",
    "--path-name", "test-path",
]


def ve_result(**fields):
    return subprocess.CompletedProcess([], 0, stdout=json.dumps({"Result": fields}), stderr="")


class VolcengineNaDiagnoseTest(unittest.TestCase):
    def run_cli(self, arguments, expected_exit):
        args = na_path_analysis.build_parser().parse_args(arguments)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as result:
            args.func(args)
        self.assertEqual(result.exception.code, expected_exit, stdout.getvalue())
        return json.loads(stdout.getvalue())

    def test_local_preview_checks_inputs_without_calling_ve(self):
        with mock.patch.object(na_path_analysis_cli.subprocess, "run") as run:
            preview = self.run_cli(["normalize", *PATH_ARGS], 0)
            gated = self.run_cli(["analyze", *PATH_ARGS, "--json"], 2)
        run.assert_not_called()
        self.assertEqual(gated["confirmation_summary"], preview["confirmation_summary"])
        self.assertEqual(preview["normalized_input"]["target_port"], 443)
        self.assertFalse(preview["normalized_input"]["save"])

    def test_policy_interception_stops_before_polling(self):
        for message, code in (
            ("safety policy requires confirmation for", "SafetyPolicyConfirmationRequired"),
            ("operation blocked by safety policy", "SafetyPolicyDenied"),
        ):
            with self.subTest(code=code):
                intercepted = subprocess.CompletedProcess([], 1, stdout="", stderr=message)
                with mock.patch.object(na_path_analysis_cli.subprocess, "run", return_value=intercepted) as run:
                    payload = self.run_cli(["analyze", *PATH_ARGS, "--confirmed", "--json"], 1)
                run.assert_called_once()
                self.assertEqual(run.call_args.args[0][1:3], ["na", "CreatePathAnalysis"])
                self.assertNotIn("--yes", run.call_args.args[0])
                self.assertEqual(payload["error_code"], code)

    def test_creation_approval_does_not_apply_to_report_queries(self):
        responses = [
            ve_result(PathId="pa-test", PathReportId="par-test"),
            ve_result(Status="Finish", Reachability="Reachable"),
        ]
        with mock.patch.object(na_path_analysis_cli.subprocess, "run", side_effect=responses) as run:
            payload = self.run_cli(["analyze", *PATH_ARGS, "--confirmed", "--yes", "--json"], 0)
        create, report = [call.args[0] for call in run.call_args_list]
        self.assertIn("--yes", create)
        self.assertNotIn("--yes", report)
        self.assertEqual(report[1:5], ["na", "GetAnalysisPathReport", "--PathReportId", "par-test"])
        self.assertEqual(payload["summary"]["conclusion"], "reachable")

    def test_report_approval_only_applies_to_first_poll(self):
        responses = [ve_result(Status="Running"), ve_result(Status="Finish", Reachability="Unreachable")]
        with (
            mock.patch.object(na_path_analysis_cli.subprocess, "run", side_effect=responses) as run,
            mock.patch.object(na_path_analysis_cli.time, "sleep"),
        ):
            payload = self.run_cli(
                ["report", "--path-report-id", "par-test", "--region", "cn-beijing", "--yes", "--json"], 0,
            )
        first, second = [call.args[0] for call in run.call_args_list]
        self.assertEqual(first, [*second, "--yes"])
        self.assertEqual(payload["summary"]["conclusion"], "unreachable")
