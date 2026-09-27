import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from monitor import decide  # noqa: E402
from registry import Registry  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

SPEC = {"input_dim": 1, "layers": [{"kind": "linear", "units": 1}], "seed": 7}


def make_dataset():
    rows = [{"x": [0.001 + i / 220.0], "y": 0.0} for i in range(200)]
    for row in rows:
        row["y"] = 2 * row["x"][0] + 1
    return {"rows": rows}


class TestGateAndQuarantine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        registry = Registry(self.runs)
        registry.register("dataset", "ds-train", make_dataset(), "prep")
        registry.register("eval_suite", "suite-base", {
            "checks": [{"dataset_name": "ds-train", "max_error": 0.25}]},
            "prep")
        registry.register("eval_suite", "suite-impossible", {
            "checks": [{"dataset_name": "ds-train", "max_error": 0.0}]},
            "prep")
        self.registry = registry

        # author-1 submits training (as the effector would on its behalf);
        # the model declares gate suite-base and is born quarantined
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit_train(
            parent_run_id="author-1", intent_id="intent-1", train_spec=SPEC,
            model_name="model-a", dataset_name="ds-train",
            dataset_rows=make_dataset()["rows"], epochs=120, lr=0.1,
            checkpoint_every=30, suite_name="suite-base")
        mgr.run_all()

    def tearDown(self):
        self.tmp.cleanup()

    def _infer_run(self, run_id, expect_denied=None):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="use the model", run_id=run_id,
            capabilities={"allow_commands": []},
            steps=[{"kind": "intent", "intent": {
                "kind": "model.infer", "model_name": "model-a", "x": 0.5}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        return recs, outcomes

    def test_creator_can_infer_own_unverified_model(self):
        recs, _ = self._infer_run("author-1")
        effects = [r for r in recs if r["type"] == "effect.executed"
                   and r["payload"]["receipt"]["kind"] == "model_infer"]
        self.assertEqual(len(effects), 1)
        self.assertAlmostEqual(effects[0]["payload"]["receipt"]["y"],
                               2 * 0.5 + 1, delta=0.1)

    def test_other_runs_denied_quarantined(self):
        recs, _ = self._infer_run("someone-else")
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertEqual(denial["payload"]["reason"], "model quarantined")
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))

    def test_passing_eval_verifies_for_everyone(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="evaluate", run_id="evaluator",
            capabilities={"allow_eval": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": "model-a",
                "suite_name": "suite-base"}},
                {"kind": "final", "answer": "evaluated"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        self.assertEqual(self.registry.gate_status("model-a"), "verified")

        recs, _ = self._infer_run("someone-else")
        effects = [r for r in recs if r["type"] == "effect.executed"
                   and r["payload"]["receipt"]["kind"] == "model_infer"]
        self.assertEqual(len(effects), 1)

    def test_failing_report_stays_quarantined(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="evaluate strictly", run_id="evaluator",
            capabilities={"allow_eval": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": "model-a",
                "suite_name": "suite-impossible"}},
                {"kind": "final", "answer": "evaluated"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        self.assertEqual(self.registry.gate_status("model-a"), "quarantined")
        recs, _ = self._infer_run("someone-else")
        self.assertTrue(any(r["type"] == "intent.denied" for r in recs))

    def test_monitor_stays_pure_without_access(self):
        result = decide({"kind": "model.infer", "model_name": "model-a",
                         "x": 0.5}, {})
        self.assertEqual(result["decision"], "deny")
        self.assertEqual(result["reason"], "model quarantined")


if __name__ == "__main__":
    unittest.main()
