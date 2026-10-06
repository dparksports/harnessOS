"""M39: the conditional engine — `when` conditions, `foreach` fan-out,
and the journaled plan."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager  # noqa: E402
from test_m24_operator import run_cli  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

CONDITIONAL_MANIFEST = {
    "name": "publisher", "version": "1.0",
    "inputs": ["topic", "mode", "hosts"],
    "steps": [
        {"name": "always", "kind": "intents", "intents": [
            {"kind": "write_file", "path": "base-{{topic}}.txt",
             "content": "base"}]},
        {"name": "verbose", "kind": "intents",
         "when": {"param": "mode", "equals": "verbose"},
         "intents": [
             {"kind": "write_file", "path": "verbose-{{topic}}.txt",
              "content": "details"}]},
        {"name": "fanout", "kind": "intents",
         "foreach": "hosts", "as": "host",
         "intents": [
             {"kind": "write_file", "path": "node-{{host}}.txt",
              "content": "deployed to {{host}}"}]}],
    "capabilities_required": {}, "outputs": []}


class TestConditionalEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        self.mgr = RunManager(os.path.join(self.root, "runs"),
                              max_workers=1)
        self.mgr.registry.register("workflow", "publisher",
                                   CONDITIONAL_MANIFEST, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, run_id, params):
        actual = self.mgr.run_workflow("publisher", params,
                                       parent_run_id=run_id)
        self.mgr.run_all()
        return actual

    def test_when_taken(self):
        run_id = self._run("w1", {"topic": "a", "mode": "verbose",
                                  "hosts": []})
        recs = [json.loads(l) for l in open(
            os.path.join(self.root, "runs", run_id,
                         "journal.jsonl")) if l.strip()]
        paths = [r["payload"]["receipt"]["path"] for r in recs
                 if r["type"] == "effect.executed"]
        self.assertIn("base-a.txt", paths)
        self.assertIn("verbose-a.txt", paths)
        plan = next(r for r in self.mgr.sysj.records
                    if r["type"] == "workflow.plan"
                    and r["payload"]["run_id"] == run_id)
        verbose = next(s for s in plan["payload"]["plan"]
                       if s["name"] == "verbose")
        self.assertTrue(verbose["included"])

    def test_when_skipped(self):
        run_id = self._run("w2", {"topic": "b", "mode": "quiet",
                                  "hosts": []})
        recs = [json.loads(l) for l in open(
            os.path.join(self.root, "runs", run_id,
                         "journal.jsonl")) if l.strip()]
        paths = [r["payload"]["receipt"]["path"] for r in recs
                 if r["type"] == "effect.executed"]
        self.assertIn("base-b.txt", paths)
        self.assertNotIn("verbose-b.txt", paths)
        plan = next(r for r in self.mgr.sysj.records
                    if r["type"] == "workflow.plan"
                    and r["payload"]["run_id"] == run_id)
        verbose = next(s for s in plan["payload"]["plan"]
                       if s["name"] == "verbose")
        self.assertFalse(verbose["included"])

    def test_foreach_fans_out_in_order(self):
        run_id = self._run("w3", {"topic": "c", "mode": "quiet",
                                  "hosts": ["alpha", "beta", "gamma"]})
        recs = [json.loads(l) for l in open(
            os.path.join(self.root, "runs", run_id,
                         "journal.jsonl")) if l.strip()]
        paths = [r["payload"]["receipt"]["path"] for r in recs
                 if r["type"] == "effect.executed"]
        self.assertEqual(paths,
                         ["base-c.txt", "node-alpha.txt",
                          "node-beta.txt", "node-gamma.txt"])
        plan = next(r for r in self.mgr.sysj.records
                    if r["type"] == "workflow.plan"
                    and r["payload"]["run_id"] == run_id)
        fanout = next(s for s in plan["payload"]["plan"]
                      if s["name"] == "fanout")
        self.assertEqual(fanout["expanded_for"],
                         ["alpha", "beta", "gamma"])

    def test_undeclared_when_param_rejected_pre_run(self):
        from manifest import check_coverage
        broken = json.loads(json.dumps(CONDITIONAL_MANIFEST))
        broken["steps"][1]["when"] = {"param": "ghost",
                                      "equals": "x"}
        with self.assertRaises(ValueError) as ctx:
            check_coverage(broken)
        self.assertIn("not a declared input", str(ctx.exception))

    def test_foreach_over_non_list_input_rejected_pre_run(self):
        from manifest import check_coverage
        broken = json.loads(json.dumps(CONDITIONAL_MANIFEST))
        broken["inputs"] = ["topic", "mode"]  # hosts no longer declared
        with self.assertRaises(ValueError) as ctx:
            check_coverage(broken)
        self.assertIn("not a declared input", str(ctx.exception))

    def test_non_list_foreach_refused_at_plan_time(self):
        with self.assertRaises(ValueError) as ctx:
            self._run("w4", {"topic": "d", "mode": "quiet",
                             "hosts": "not-a-list"})
        self.assertIn("must be a list", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
