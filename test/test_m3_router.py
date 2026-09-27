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


def rows_for(fn, lo, hi, n=200):
    return {"rows": [{"x": [lo + (hi - lo) * i / n],
                      "y": fn(lo + (hi - lo) * i / n)} for i in range(n)]}


class TestRouter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        registry = Registry(self.runs)
        registry.register("dataset", "ds-a",
                          rows_for(lambda x: 2 * x + 1, 0.0, 1.0), "prep")
        registry.register("dataset", "ds-b",
                          rows_for(lambda x: -x + 5, 10.0, 11.0), "prep")
        for suite, ds in (("suite-a", "ds-a"), ("suite-b", "ds-b")):
            registry.register("eval_suite", suite, {
                "checks": [{"dataset_name": ds, "max_error": 0.3}]}, "prep")
        self.registry = registry

        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit_train(parent_run_id="supervisor", intent_id="i-a",
                         train_spec=SPEC, model_name="base-a",
                         dataset_name="ds-a",
                         dataset_rows=rows_for(lambda x: 2 * x + 1,
                                               0.0, 1.0)["rows"],
                         epochs=150, lr=0.1, checkpoint_every=50,
                         suite_name="suite-a")
        mgr.submit_train(parent_run_id="supervisor", intent_id="i-b",
                         train_spec=SPEC, model_name="base-b",
                         dataset_name="ds-b",
                         dataset_rows=rows_for(lambda x: -x + 5,
                                               10.0, 11.0)["rows"],
                         epochs=150, lr=0.1, checkpoint_every=50,
                         suite_name="suite-b")
        mgr.run_all()
        # both verified via eval
        mgr.submit(RunSpec(
            goal="evaluate both", run_id="evaluator",
            capabilities={"allow_eval": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": "base-a",
                "suite_name": "suite-a"}},
                {"kind": "intent", "intent": {
                    "kind": "eval.run", "model_name": "base-b",
                    "suite_name": "suite-b"}},
                {"kind": "final", "answer": "e"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        assert self.registry.gate_status("base-a") == "verified"
        assert self.registry.gate_status("base-b") == "verified"
        self.mgr = mgr

    def tearDown(self):
        self.tmp.cleanup()

    def _route(self, x, router="router-main", caps=None):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="route an input", run_id=f"router-{x}",
            capabilities=caps if caps is not None else
            {"allow_routers": ["router-main"]},
            steps=[{"kind": "intent", "intent": {
                "kind": "model.route", "router_name": router, "x": x}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, f"router-{x}",
                               "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_publish_and_route_to_the_right_base(self):
        self.registry.register("router", "router-main", {
            "rules": [{"if_x_max": 5.0, "model_name": "base-a"}],
            "default": "base-b"}, "prep")
        recs = self._route(0.5)
        receipt = next(r for r in recs if r["type"] == "effect.executed")[
            "payload"]["receipt"]
        self.assertEqual(receipt["routed_to"], "base-a")
        self.assertAlmostEqual(receipt["y"], 2 * 0.5 + 1, delta=0.15)

        recs = self._route(10.5)
        receipt = next(r for r in recs if r["type"] == "effect.executed")[
            "payload"]["receipt"]
        self.assertEqual(receipt["routed_to"], "base-b")
        self.assertAlmostEqual(receipt["y"], -10.5 + 5, delta=0.15)

    def test_default_rule_fires(self):
        self.registry.register("router", "router-main", {
            "rules": [{"if_x_max": 5.0, "model_name": "base-a"}],
            "default": "base-b"}, "prep")
        recs = self._route(50.0)  # beyond every rule -> default
        receipt = next(r for r in recs if r["type"] == "effect.executed")[
            "payload"]["receipt"]
        self.assertEqual(receipt["routed_to"], "base-b")

    def test_router_referencing_quarantined_model_rejected(self):
        self.mgr.submit_train(parent_run_id="supervisor", intent_id="i-c",
                              train_spec=SPEC, model_name="base-c",
                              dataset_name="ds-a",
                              dataset_rows=rows_for(lambda x: 2 * x + 1,
                                                    0.0, 1.0)["rows"],
                              epochs=300, lr=0.1, checkpoint_every=50,
                              suite_name="suite-a")
        self.mgr.run_all()  # trained (different epochs -> different artifact)
        # never evaluated -> quarantined
        assert self.registry.gate_status("base-c") == "quarantined"
        with self.assertRaises(ValueError):
            self.registry.register("router", "router-bad", {
                "rules": [{"if_x_max": 5.0, "model_name": "base-c"}],
                "default": "base-a"}, "prep")

    def test_route_without_grant_denied(self):
        self.registry.register("router", "router-main", {
            "rules": [{"if_x_max": 5.0, "model_name": "base-a"}],
            "default": "base-b"}, "prep")
        recs = self._route(0.5, caps={})
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertIn("not in allow_routers", denial["payload"]["reason"])


if __name__ == "__main__":
    unittest.main()
