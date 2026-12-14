"""验证 OPC 项目运行目录、扫描输入与验收证据的归属。"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock


OPC = Path(__file__).resolve().parents[1] / "plugins" / "volcengine-opc"


def load_script(name, relative):
    spec = importlib.util.spec_from_file_location(name, OPC / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


COMMON = load_script("opc_runtime_common", "skills/volcengine-app-verify/volcengine-security-penetration/scripts/common.py")
ACCEPTANCE = load_script("opc_runtime_acceptance", "skills/volcengine-app-verify/scripts/check_acceptance.py")
EVIDENCE = load_script("opc_runtime_evidence", "skills/volcengine-app-prepare/volcengine-cloud-security-detection/scripts/evidence.py")


class RuntimePathsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.runtime = self.project / ".runtime"

    def test_security_outputs_can_use_project_runtime(self):
        for path in (self.runtime, self.runtime / "security/evidence", self.runtime / "docs/report.html"):
            with self.subTest(path=path):
                self.assertEqual(COMMON.work_path(path, self.project), path)

    def test_legacy_external_security_directory_remains_supported(self):
        path = self.root / "legacy-security"
        self.assertEqual(COMMON.work_path(path, self.project), path)

    def test_security_outputs_reject_source_and_root_docs(self):
        for path in (self.project, self.project / "docs", self.project / "infra", self.project / ".runtime-copy"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "under .runtime"):
                COMMON.work_path(path, self.project)

    def test_security_outputs_reject_runtime_child_symlink_escape(self):
        self.runtime.mkdir()
        for target in (self.project / "private", self.root / "outside"):
            target.mkdir()
            link = self.runtime / "escape"
            link.symlink_to(target, target_is_directory=True)
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "resolving symlinks"):
                COMMON.work_path(link / "report", self.project)
            link.unlink()

    def test_security_outputs_reject_runtime_root_symlink_escape(self):
        target = self.root / "outside"
        target.mkdir()
        self.runtime.symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "resolving symlinks"):
            COMMON.work_path(self.runtime / "report", self.project)

    def test_security_outputs_reject_plugin_directory(self):
        with self.assertRaisesRegex(ValueError, "outside the plugin"):
            COMMON.work_path(OPC / ".runtime/evidence", self.project)

    def write_acceptance(self, work):
        """构造绑定版本、清单摘要与真实证据文件的最小验收记录。"""
        work.mkdir(parents=True)
        records = self.runtime / "records"
        records.mkdir(parents=True, exist_ok=True)
        evidence = work / "response.txt"
        evidence.write_text("synthetic response\n", encoding="utf-8")
        checklist = {
            "schema_version": 1,
            "scope": {"application_version": "1.0.0", "artifact_reference": "fixture-v1",
                      "config_version": "1", "platform": "ecs", "entry_access": "public"},
            "requirements": {"frontend": False, "persistent_data": False,
                             "observability": False, "temporary_access": False},
            "function_ids": ["FUNC_MAIN"],
            "items": [
                {"id": "B1", "category": "business", "function_id": "FUNC_MAIN", "required": True,
                 "description": "业务入口", "expected": "有效响应", "verification": "读取响应"},
                {"id": "R1", "category": "runtime", "required": True,
                 "description": "运行状态", "expected": "就绪", "verification": "读取状态"},
                {"id": "REC1", "category": "recovery", "required": True,
                 "description": "恢复检查", "expected": "可恢复", "verification": "核对记录"},
                {"id": "S1", "category": "security", "required": True,
                 "description": "安全检查", "expected": "完成", "verification": "核对证据"},
            ],
        }
        checklist_path = records / "checklist.json"
        checklist_bytes = json.dumps(checklist).encode("utf-8")
        checklist_path.write_bytes(checklist_bytes)
        results = {
            "schema_version": 1, "scope": checklist["scope"],
            "checklist_sha256": hashlib.sha256(checklist_bytes).hexdigest(),
            "published_at": "2020-01-01T00:00:00Z", "started_at": "2020-01-01T00:01:00Z",
            "finished_at": "2020-01-01T00:02:00Z",
            "items": [{"id": item["id"], "status": "passed",
                       "evidence": [{"path": str(evidence), "sha256": hashlib.sha256(evidence.read_bytes()).hexdigest()}]}
                      for item in checklist["items"]],
        }
        results_path = work / "results.json"
        results_path.write_text(json.dumps(results), encoding="utf-8")
        return checklist_path, results_path, evidence

    def test_acceptance_passes_with_runtime_checklist_and_evidence(self):
        work = self.runtime / "verify"
        checklist, results, _ = self.write_acceptance(work)
        result = ACCEPTANCE.evaluate(checklist, results, self.project, work)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["required_items"], 4)

    def test_acceptance_preserves_legacy_external_work_directory(self):
        work = self.root / "legacy-verify"
        checklist, results, _ = self.write_acceptance(work)
        self.assertEqual(ACCEPTANCE.evaluate(checklist, results, self.project, work)["status"], "PASS")

    def test_acceptance_rejects_business_source_work_directory(self):
        with self.assertRaisesRegex(ValueError, "under .runtime"):
            ACCEPTANCE.evaluate(self.project / "checklist.json", self.project / "results.json",
                                self.project, self.project / "verify")

    def test_acceptance_rejects_runtime_work_symlink_escape(self):
        self.runtime.mkdir()
        target = self.root / "outside"
        target.mkdir()
        link = self.runtime / "verify"
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "resolving symlinks"):
            ACCEPTANCE.evaluate(self.project / "checklist.json", link / "results.json", self.project, link)

    def test_acceptance_rejects_evidence_symlink_to_source(self):
        work = self.runtime / "verify"
        checklist, results, evidence = self.write_acceptance(work)
        source = self.project / "source.txt"
        source.write_bytes(evidence.read_bytes())
        evidence.unlink()
        evidence.symlink_to(source)
        with self.assertRaises(ValueError):
            ACCEPTANCE.evaluate(checklist, results, self.project, work)

    def test_acceptance_still_rejects_changed_evidence(self):
        work = self.runtime / "verify"
        checklist, results, evidence = self.write_acceptance(work)
        evidence.write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Evidence file or digest differs"):
            ACCEPTANCE.evaluate(checklist, results, self.project, work)

    def test_inventory_prunes_runtime_and_preserves_hidden_business_files(self):
        paths = ("app.py", "ignored.py", ".hidden.py", ".runtime-like/business.py", "module/.runtime/business.py",
                 ".runtime/docs/report.html", ".runtime/staging/copied.py", ".git/ignored.py")
        for name in paths:
            file = self.project / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("synthetic content\n", encoding="utf-8")
        (self.project / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
        with mock.patch.object(EVIDENCE.os, "scandir", wraps=os.scandir) as scandir:
            result = EVIDENCE.inventory(self.project)
        self.assertEqual(set(result["files"]), set(paths[:4]))
        self.assertEqual(result["errors"], [])
        self.assertEqual(set(result["excluded"]),
                         {".runtime/", "module/.runtime/business.py"})
        self.assertFalse(any(self.runtime == Path(call.args[0]) or self.runtime in Path(call.args[0]).parents
                             for call in scandir.call_args_list))


if __name__ == "__main__":
    unittest.main()
