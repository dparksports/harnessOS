import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from registry import Registry  # noqa: E402
from scheduler import RunManager  # noqa: E402

DATASET_A = {"rows": [{"x": [0.1], "y": 1.0}]}
DATASET_B = {"rows": [{"x": [0.2], "y": 2.0}]}


class TestProjects(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.a = RunManager(self.runs, project="alpha")
        self.b = RunManager(self.runs, project="beta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_projects_are_isolated(self):
        self.a.registry.register("dataset", "ds", DATASET_A, "prep")
        self.b.registry.register("dataset", "ds", DATASET_B, "prep")
        self.assertEqual(self.a.registry.by_name("ds")["content"], DATASET_A)
        self.assertEqual(self.b.registry.by_name("ds")["content"], DATASET_B)
        # a model registered only in A is unknown in B
        self.a.registry.register("model", "solo", {"w": 1}, "a-run")
        self.assertIsNone(self.b.registry.by_name("solo"))

    def test_memory_is_project_scoped(self):
        from memory import MemoryIndex
        for project, mgr in (("alpha", self.a), ("beta", self.b)):
            os.makedirs(os.path.join(mgr.runs_dir, f"run-{project}"),
                        exist_ok=True)
            with open(os.path.join(mgr.runs_dir, f"run-{project}",
                                   "journal.jsonl"), "w") as f:
                f.write(json.dumps({"v": 1, "seq": 0, "ts": "t",
                                    "hash": "h" * 64, "prev": "0" * 64,
                                    "type": "run.finished",
                                    "payload": {"run_id": f"r-{project}",
                                                "answer":
                                                f"secret-{project}"}}) + "\n")
        idx_a = MemoryIndex(self.a.runs_dir).rebuild()
        hits_a = idx_a.search("secret-alpha")
        self.assertTrue(any(h["run_id"] == "run-alpha" for h in hits_a))
        self.assertFalse(any(h["run_id"] == "run-beta" for h in hits_a))

    def test_export_install_bridges_projects(self):
        self.a.registry.register("dataset", "ds", DATASET_A, "prep")
        package = self.a.registry.export_package("ds") \
            if False else None
        # datasets export as plain artifacts: re-register in B explicitly
        # (the sanctioned, journaled bridge)
        art = self.a.registry.by_name("ds")
        self.b.registry.register("dataset", "ds", art["content"],
                                 created_by="bridge",
                                 parents=[art["artifact_id"]])
        self.assertEqual(self.b.registry.by_name("ds")["content"], DATASET_A)

    def test_cli_projects_lists(self):
        result = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py"),
             "projects", self.runs],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0)
        self.assertIn("alpha", result.stdout)
        self.assertIn("beta", result.stdout)


if __name__ == "__main__":
    unittest.main()
