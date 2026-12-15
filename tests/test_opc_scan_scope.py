"""Regression checks for OPC scan file selection and scope forwarding."""
import importlib.util
import io
from contextlib import redirect_stdout
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / (
    "plugins/volcengine-opc/skills/volcengine-app-prepare/"
    "volcengine-cloud-security-detection/scripts"
)


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EVIDENCE = load("opc_scan_evidence", "evidence.py")
with mock.patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    ROUND = load("opc_scan_round", "round.py")


class ScanScopeTests(unittest.TestCase):
    def test_default_scope_keeps_business_files_and_records_exclusions(self):
        kept = ["backend/app.py", "frontend/index.html", "config/app.json",
                "frontend/docs/help.html", "backend/infra.py", ".hidden.py",
                "docs/architecture.html", "infra/main.tf"]
        omitted = [".runtime/app.py",
                   "backend/.runtime/trace.json", "server.log", "backend/server.log",
                   ".venv/lib/app.py", "frontend/node_modules/package/app.js"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in kept + omitted:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test\n")
            result = EVIDENCE.inventory(root)
            self.assertEqual(set(result["files"]), set(kept))
            self.assertEqual(set(result["excluded"]),
                             (set(omitted) - {".runtime/app.py"}) | {".runtime/"})
            self.assertEqual(result["errors"], [])
            for policy in result["excluded"].values():
                self.assertTrue(policy["reason"])
                self.assertTrue(policy["authorization_ref"])
            self.assertEqual(result, EVIDENCE.inventory(root, result["scope"]))

    def test_custom_scope_is_not_mutated_and_cannot_remove_defaults(self):
        scope = {"exclusions": [{"pattern": "generated/*", "reason": "Generated",
                                 "authorization_ref": "user-request"}]}
        with tempfile.TemporaryDirectory() as directory:
            result = EVIDENCE.inventory(directory, scope)
        self.assertEqual(len(scope["exclusions"]), 1)
        self.assertIn(".runtime/*", [p["pattern"] for p in result["scope"]["exclusions"]])
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                EVIDENCE.inventory(directory, {"exclusions": [{"pattern": "*"}]})

    def test_excluded_symlink_is_not_read_but_business_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "project"
            (root / ".runtime").mkdir(parents=True)
            external = base / "external.py"
            external.write_text("test\n")
            (root / ".runtime/link.py").symlink_to(external)
            (root / "app.py").symlink_to(external)
            result = EVIDENCE.inventory(root)
            self.assertIn(".runtime/", result["excluded"])
            self.assertEqual([e["message"].split(":")[0] for e in result["errors"]],
                             ["app.py"])

    def test_project_runtime_staging_remains_a_valid_source_target(self):
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory) / ".runtime/staging"
            staging.mkdir(parents=True)
            (staging / "app.py").write_text("test\n")
            result = EVIDENCE.inventory(staging)
            self.assertEqual(set(result["files"]), {"app.py"})
            self.assertEqual(result["errors"], [])

    def test_round_scan_and_rescan_forward_scope_before_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "rules.yml").write_text("rules: []\n")
            for phase in ("scan", "rescan"):
                argv = ["round.py", phase, "--target", directory, "--output", directory,
                        "--rules", directory + "/rules.yml", "--semgrep", "semgrep",
                        "--scope", directory + "/scope.json", "--no-init",
                        "--tests", sys.executable, "-m", "unittest"]
                if phase == "rescan":
                    argv[2:2] = ["--baseline", directory + "/before"]
                with mock.patch.object(sys, "argv", argv), \
                     mock.patch.object(ROUND, "start_dependency_audit", return_value=None), \
                     mock.patch.object(ROUND, "collect_dependency_audit", return_value={}), \
                     mock.patch.object(ROUND, "load_json", return_value={"scan_status": "completed"}), \
                     mock.patch.object(ROUND, "write_triage", return_value="triage.md"), \
                     mock.patch.object(Path, "exists", return_value=False), \
                     mock.patch.object(Path, "mkdir"), mock.patch.object(Path, "write_text"), \
                     mock.patch.object(ROUND.subprocess, "run", return_value=mock.Mock(returncode=0)) as run, \
                     redirect_stdout(io.StringIO()):
                    ROUND.main()
                    command = run.call_args.args[0]
                    self.assertEqual(command[command.index("--scope") + 1],
                                     str(Path(directory, "scope.json").resolve()))
                    self.assertLess(command.index("--scope"), command.index("--tests"))


if __name__ == "__main__":
    unittest.main()
