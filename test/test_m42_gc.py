"""M42: the garbage collector — reachability-gated, dry-run default,
recoverable trash."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from test_m24_operator import run_cli  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class TestGarbageCollector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        self.mgr = RunManager(os.path.join(self.root, "runs"),
                              max_workers=1)
        self.registry = self.mgr.registry
        # genuinely different datasets: identical content would share
        # one artifact id and alias the lineage (documented caveat)
        self.registry.register("eval_suite", "kept-suite",
                               {"checks": [{"dataset_name": "kept-ds",
                                            "max_error": 0.25}]}, "prep")
        self.registry.register("dataset", "kept-ds",
                               {"rows": [{"x": [0.5], "y": 1.0}]}, "prep")
        self.registry.register("dataset", "orphan-ds",
                               {"rows": [{"x": [0.6], "y": 1.1}]}, "prep")
        self.registry.register("dataset", "orphan-ds-2",
                               {"rows": [{"x": [0.7], "y": 1.2}]}, "prep")
        self.registry.register("policy", "kept-policy",
                               {"rules": [], "vectors": [
                                   {"intent": {"kind": "write_file",
                                               "path": "p",
                                               "content": "x"},
                                    "expect": "default"}]}, "prep")
        # kept-ds is referenced: a model was trained from it
        self.mgr.submit(RunSpec(
            goal="train", run_id="keeper",
            capabilities={"allow_train": True,
                          "allow_datasets": ["kept-ds"],
                          "max_train_params": 10},
            steps=[{"kind": "intent", "intent": {
                "kind": "train.start",
                "spec": {"input_dim": 1,
                         "layers": [{"kind": "linear", "units": 1}],
                         "seed": 7},
                "dataset_name": "kept-ds", "model_name": "kept-model",
                "epochs": 10, "lr": 0.2, "suite_name": "kept-suite"}},
                {"kind": "final", "answer": "trained"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        self.mgr.submit(RunSpec(
            goal="eval", run_id="kept-evaluator",
            capabilities={"allow_eval": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": "kept-model",
                "suite_name": "kept-suite"}},
                {"kind": "final", "answer": "evaluated"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_is_the_default(self):
        code, payload = run_cli("--json", "--root", self.root, "gc")
        self.assertEqual(code, 0)
        self.assertFalse(payload["commit"])
        self.assertIn("orphan-ds", payload["would_move"])
        self.assertIn("orphan-ds-2", payload["would_move"])
        # nothing moved
        self.assertIsNotNone(self.registry.by_name("orphan-ds"))

    def test_governance_kinds_are_roots(self):
        code, payload = run_cli("--json", "--root", self.root, "gc")
        self.assertEqual(code, 0)
        self.assertNotIn("kept-policy", payload["would_move"])

    def test_pinned_artifacts_survive(self):
        code, payload = run_cli("--json", "--root", self.root, "gc",
                                "--pin", "orphan-ds")
        self.assertEqual(code, 0)
        self.assertNotIn("orphan-ds", payload["would_move"])
        self.assertIn("orphan-ds-2", payload["would_move"])

    def test_commit_moves_to_recoverable_trash(self):
        code, payload = run_cli("--json", "--root", self.root, "gc",
                                "--commit")
        self.assertEqual(code, 0)
        self.assertIn("orphan-ds", payload["moved"])
        # trashed artifacts are registered as trashed in the trash ledger
        trash_journal = os.path.join(self.root, "runs", "trash",
                                     "trash.journal.jsonl")
        recs = [json.loads(l) for l in open(trash_journal) if l.strip()]
        trashed = {r["payload"]["name"] for r in recs
                   if r["type"] == "artifact.trashed"}
        self.assertEqual(trashed, {"orphan-ds", "orphan-ds-2"})
        # keep-set survives
        self.assertIsNotNone(self.registry.by_name("kept-ds"))
        self.assertIsNotNone(self.registry.by_name("kept-policy"))


if __name__ == "__main__":
    unittest.main()
