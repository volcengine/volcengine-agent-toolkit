"""Coverage counts are anchored to the list response, including failed lookups."""
import importlib.util
import unittest
from pathlib import Path


PATH = (Path(__file__).resolve().parents[1] / "plugins/volcengine-database/skills"
        / "volcengine-redis/scripts/allowlist_coverage.py")
spec = importlib.util.spec_from_file_location("allowlist_coverage", PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AllowlistCoverageTests(unittest.TestCase):
    def test_complete_and_missing_group(self):
        groups = ["a", "b", "a"]
        details = {"a": {"AssociatedInstances": [{"InstanceId": "target"}]},
                   "b": {"AssociatedInstances": []}}
        result = module.binding_coverage(groups, details, "target", True)
        self.assertEqual(result, dict(total=2, verified=2, pending_listed=[], bound=["a"]))
        del details["b"]
        result = module.binding_coverage(groups, details, "target", True)
        self.assertEqual(result, dict(total=2, verified=1, pending_listed=["b"], bound=["a"]))

    def test_partial_listing_and_unusable_members(self):
        details = {"a": {"AssociatedInstances": [{}]}, "other": {"AssociatedInstances": []}}
        result = module.binding_coverage(["a"], details, "target", False)
        self.assertEqual(result, dict(total=None, verified=0, pending_listed=["a"], bound=[]))
