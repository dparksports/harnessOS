import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from registry import Registry  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

SPEC = {"input_dim": 1, "layers": [{"kind": "linear", "units": 1}], "seed": 7}


def rows_for(fn, lo, hi, n=60):
    return {"rows": [{"x": [lo + (hi - lo) * i / n],
                      "y": fn(lo + (hi - lo) * i / n)} for i in range(n)]}


class TestAdapters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        registry = Registry(self.runs)
        registry.register("dataset", "ds-base",
                          rows_for(lambda x: 2 * x + 1, 0.0, 1.0, 200),
                          "prep")
        registry.register("dataset", "ds-extra",
                          rows_for(lambda x: 2 * x + 1, 0.9, 1.2), "prep")
        registry.register("dataset", "ds-conflict",
                          rows_for(lambda x: 3 * x + 2, 0.0, 1.0), "prep")
        registry.register("eval_suite", "suite-adapter", {
            "checks": [{"dataset_name": "ds-base", "max_error": 0.4},
                       {"dataset_name": "ds-extra", "max_error": 0.4}]},
            "prep")
        registry.register("eval_suite", "suite-bad", {
            "checks": [{"dataset_name": "ds-extra", "max_error": 0.4}]},
            "prep")
        registry.register("eval_suite", "suite-conflict", {
            "checks": [{"dataset_name": "ds-conflict", "max_error": 0.05},
                       {"dataset_name": "ds-base", "max_error": 0.4}]},
            "prep")
        registry.register("eval_suite", "suite-base", {
            "checks": [{"dataset_name": "ds-base", "max_error": 0.25}]},
            "prep")
        self.registry = registry

        mgr = RunManager(self.runs, max_workers=1)
        parent_store = os.path.join(
            self.runs, "artifact-store")
        mgr.submit_train(parent_run_id="author-1", intent_id="intent-1",
                         train_spec=SPEC, model_name="model-a",
                         dataset_name="ds-base",
                         dataset_rows=rows_for(lambda x: 2 * x + 1,
                                               0.0, 1.0, 200)["rows"],
                         epochs=120, lr=0.1, checkpoint_every=30,
                         suite_name="suite-base")
        mgr.run_all()
        model = registry.by_name("model-a")
        self.parent_bytes = open(
            registry._store_path(model["artifact_id"]), "rb").read()

    def tearDown(self):
        self.tmp.cleanup()

    def _finetune(self, adapter_name, dataset_name, suite_name):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="extend the model", run_id="author-1",
            capabilities={"allow_train": True,
                          "allow_datasets": [dataset_name],
                          "max_train_params": 10,
                          "model_access": {"model-a": "creator"}},
            steps=[{"kind": "intent", "intent": {
                "kind": "train.finetune", "parent_name": "model-a",
                "dataset_name": dataset_name, "adapter_name": adapter_name,
                "suite_name": suite_name, "epochs": 120, "lr": 0.1,
                "checkpoint_every": 30}},
                {"kind": "final", "answer": "submitted"}],
            clock=LogicalClock(BASE_MS)))
        return mgr.run_all()

    def _eval(self, run_id, model_name, suite_name):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="evaluate", run_id=run_id, capabilities={"allow_eval": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": model_name,
                "suite_name": suite_name}},
                {"kind": "final", "answer": "e"}],
            clock=LogicalClock(BASE_MS)))
        return mgr.run_all()

    def test_finetune_publishes_lineage_linked_adapter(self):
        self._finetune("adapter-a", "ds-extra", "suite-adapter")
        adapter = self.registry.by_name("adapter-a")
        self.assertIsNotNone(adapter)
        self.assertEqual(adapter["kind"], "adapter")
        parent = self.registry.by_name("model-a")
        self.assertEqual(adapter["content"]["parent_id"],
                         parent["artifact_id"])
        self.assertEqual(adapter["lineage"]["parents"],
                         [parent["artifact_id"]])
        # the parent is immutable: identical bytes before and after
        self.assertEqual(open(self.registry._store_path(
            parent["artifact_id"]), "rb").read(), self.parent_bytes)
        # trained on the same underlying line: it holds both checks
        self.assertEqual(self.registry.gate_status("adapter-a"), "quarantined")
        self._eval("evaluator", "adapter-a", "suite-adapter")
        self.assertEqual(self.registry.gate_status("adapter-a"), "verified")

    def test_gate_without_regression_check_rejected_at_publish(self):
        parent = self.registry.by_name("model-a")
        with self.assertRaises(ValueError):
            self.registry.register(
                "adapter", "bad-adapter",
                {"parent_id": parent["artifact_id"],
                 "weights": {"w": 3.0, "b": 2.0}},
                created_by="author-1", parents=[parent["artifact_id"]],
                gate={"suite_name": "suite-bad"})

    def test_conflicting_data_fails_regression_and_stays_quarantined(self):
        self._finetune("adapter-c", "ds-conflict", "suite-conflict")
        self._eval("evaluator", "adapter-c", "suite-conflict")
        self.assertEqual(self.registry.gate_status("adapter-c"),
                         "quarantined")

    def test_inference_through_verified_adapter_uses_tuned_weights(self):
        self._finetune("adapter-a", "ds-extra", "suite-adapter")
        self._eval("evaluator", "adapter-a", "suite-adapter")
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="infer via adapter", run_id="consumer",
            capabilities={"allow_commands": []},
            steps=[{"kind": "intent", "intent": {
                "kind": "model.infer", "model_name": "adapter-a",
                "x": 1.0}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, "consumer", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        effects = [r for r in recs if r["type"] == "effect.executed"]
        self.assertEqual(len(effects), 1)
        self.assertAlmostEqual(effects[0]["payload"]["receipt"]["y"], 3.0,
                               delta=0.4)


if __name__ == "__main__":
    unittest.main()
