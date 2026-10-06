"""M49: the artifact search."""
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402
from harness_cli import EXIT_OK  # noqa: E402


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        from scheduler import RunManager, RunSpec
        from ledger import LogicalClock
        from datetime import datetime, timezone
        BASE_MS = int(datetime(2026, 9, 26,
                               tzinfo=timezone.utc).timestamp() * 1000)
        mgr = RunManager(os.path.join(self.root, "runs"), max_workers=1)
        mgr.registry.register("dataset", "sales-2026",
                              {"rows": [{"region": "emea"}]}, "prep")
        mgr.registry.register("dataset", "costs-2026",
                              {"rows": [{"region": "apac"}]}, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def test_name_substring(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "search", "sales")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual([r["name"] for r in payload["results"]],
                         ["sales-2026"])

    def test_content_substring_and_kind_filter(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "search", "emea")
        self.assertEqual([r["name"] for r in payload["results"]],
                         ["sales-2026"])
        code, payload = run_cli("--json", "--root", self.root,
                                "search", "2026", "--kind", "dataset")
        self.assertEqual(len(payload["results"]), 2)
        self.assertTrue(all(r["kind"] == "dataset"
                            for r in payload["results"]))


if __name__ == "__main__":
    unittest.main()
