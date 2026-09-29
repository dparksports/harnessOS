import json, os, sys, tempfile, unittest
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from ledger import LogicalClock, verify_chain
from scheduler import RunManager, RunSpec
from trainer import ToyTrainer, NumPyTrainer
from model import CannedModel, TieredCannedModel
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

class TestPreemption(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
    def tearDown(self):
        self.tmp.cleanup()
    def test_priority_field_stored(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="hi", run_id="low", capabilities={},
                           steps=[{"kind": "final", "answer": "x"}],
                           priority=9, clock=LogicalClock(BASE_MS)))
        mgr.submit(RunSpec(goal="hi", run_id="high", capabilities={},
                           steps=[{"kind": "final", "answer": "x"}],
                           priority=0, clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        self.assertEqual(outcomes_get(mgr, "low"), "finished")
    def test_priority_sorting(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="g", run_id="low-p", capabilities={},
                           steps=[{"kind": "final", "answer": "x"}],
                           priority=9, clock=LogicalClock(BASE_MS)))
        mgr.submit(RunSpec(goal="g", run_id="high-p", capabilities={},
                           steps=[{"kind": "final", "answer": "x"}],
                           priority=0, clock=LogicalClock(BASE_MS)))
        mgr.run_all(max_workers=1)
        order = [r["payload"]["run_id"] for r in mgr.sysj.records
                 if r["type"] == "sched.dequeued"]
        self.assertEqual(order, ["high-p", "low-p"])

def outcomes_get(mgr, rid):
    for r in mgr.sysj.records:
        if r["type"] == "sched.completed" and r["payload"]["run_id"] == rid:
            return r["payload"]["outcome"]
    return None

class TestTrainerBackends(unittest.TestCase):
    def test_numpy_converges(self):
        rows = [{"x": [0.001 + i / 220.0],
                 "y": 2 * (0.001 + i / 220.0) + 1} for i in range(200)]
        result = NumPyTrainer().train(rows, 100, 0.1)
        self.assertLess(result["final_loss"], 0.1)
    def test_numpy_deterministic(self):
        rows = [{"x": [0.5], "y": 2.0}]
        a = NumPyTrainer().train(rows, 10, 0.1)
        b = NumPyTrainer().train(rows, 10, 0.1)
        self.assertEqual(a, b)

class TestModelMerge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)
        self.reg = self.mgr.registry
        for name, w, b in (("a", 2.0, 1.0), ("b", 4.0, 3.0)):
            self.reg.register("model", name,
                              {"weights": {"w": w, "b": b},
                               "spec": {}, "dataset_name": "d"},
                               "test", gate={"suite_name": "s"})
            self.reg.register(
                "fact", f"fact:model-gate:{name}",
                {"claim_kind": "model-gate",
                 "model_id": self.reg.by_name(name)["artifact_id"],
                 "model_name": name, "suite_name": "s", "passed": True},
                created_by="test")
    def tearDown(self):
        self.tmp.cleanup()
    def test_merge_creates_gated_model(self):
        mgr = self.mgr
        mgr.submit(RunSpec(goal="merge", run_id="merger",
                           capabilities={"allow_train": True,
                                         "model_access": {"a": "verified",
                                                          "b": "verified"}},
                           steps=[{"kind": "intent", "intent": {
                               "kind": "model.merge", "base_name": "a",
                               "adapter_names": ["a", "b"],
                               "merged_name": "merged",
                               "suite_name": "s", "weights": [0.5, 0.5]}},
                               {"kind": "final", "answer": "merged"}],
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        merged = self.reg.by_name("merged")
        self.assertIsNotNone(merged)
        expected_w = (2.0 + 4.0) / 2
        self.assertAlmostEqual(merged["content"]["weights"]["w"],
                               expected_w, places=5)

if __name__ == "__main__":
    unittest.main()
