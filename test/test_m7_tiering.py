import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from model import CannedModel, TieredCannedModel  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from tiering import classify  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

WRITE_STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": f"r{i}.txt", "content": "x"}}
    for i in range(3)]
WRITE_STEPS.append({"kind": "final", "answer": "writes done"})
COMPLEX_STEPS = [{"kind": "final", "answer": "complex done"}]


class TestTiering(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.registry = RunManager(self.runs).registry
        self.registry.register("model_policy", "policy", {
            "routine": {"model": "small"},
            "complex": {"model": "large"},
            "rule": {"max_context_tokens": 1}}, "prep")
        self.registry.register("model_policy", "policy-loose", {
            "routine": {"model": "small"},
            "complex": {"model": "large"},
            "rule": {"max_context_tokens": 10 ** 9}}, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, run_id, policy_name):
        mgr = RunManager(self.runs, max_workers=1)
        model = TieredCannedModel(
            routine=CannedModel(WRITE_STEPS, name="small"),
            complex_model=CannedModel(COMPLEX_STEPS, name="large"))
        mgr.submit(RunSpec(goal="g", run_id=run_id,
                           capabilities={"allow_commands": [],
                                         "model_policy": policy_name},
                           model=model, clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_classify_pure(self):
        self.assertEqual(classify(50, {"max_context_tokens": 100}),
                         "routine")
        self.assertEqual(classify(500, {"max_context_tokens": 100}),
                         "complex")
        self.assertEqual(classify(500, {}), "complex")

    def test_tight_threshold_sends_everything_complex(self):
        recs = self._run("tight", "policy")
        tiers = [r["payload"]["tier"] for r in recs
                 if r["type"] == "model.turn"]
        self.assertTrue(tiers)
        self.assertTrue(all(t == "complex" for t in tiers))

    def test_loose_threshold_sends_everything_routine(self):
        recs = self._run("loose", "policy-loose")
        tiers = [r["payload"]["tier"] for r in recs
                 if r["type"] == "model.turn"]
        self.assertTrue(tiers)
        self.assertTrue(all(t == "routine" for t in tiers))
        # the routine tier's script ran: the writes happened
        self.assertTrue(any(r["type"] == "effect.executed" for r in recs))

    def test_usage_metered_identically_across_tiers(self):
        tight = [r["payload"]["usage"] for r in self._run("t1", "policy")
                 if r["type"] == "model.turn"]
        loose = [r["payload"]["usage"] for r in self._run("t2", "policy-loose")
                 if r["type"] == "model.turn"]
        # usage is metered the same way regardless of tier
        self.assertTrue(all(u["input_tokens"] > 0 for u in tight))
        self.assertTrue(all(u["input_tokens"] > 0 for u in loose))
        self.assertTrue(all(u["output_tokens"] >= 0 for u in tight))

    def test_no_policy_no_tier_field(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="g", run_id="plain",
                           capabilities={"allow_commands": []},
                           model=CannedModel(WRITE_STEPS),
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, "plain", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        self.assertFalse(any("tier" in r["payload"] for r in recs
                             if r["type"] == "model.turn"))


if __name__ == "__main__":
    unittest.main()
