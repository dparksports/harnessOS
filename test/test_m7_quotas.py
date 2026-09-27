import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from scheduler import QuotaExceeded, RunManager, RunSpec  # noqa: E402
from protocol import QUOTA_EXCEEDED  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "out.txt", "content": "x" * 60}},
    {"kind": "final", "answer": "done"}]


class TestQuotas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_quota_exceeded_refuses_submission(self):
        mgr = RunManager(self.runs, max_workers=1, project_quota_tokens=100)
        mgr.submit(RunSpec(goal="g1", run_id="r1",
                           capabilities={"allow_commands": []}, steps=STEPS,
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with self.assertRaises(QuotaExceeded):
            mgr.submit(RunSpec(goal="g2", run_id="r2",
                               capabilities={"allow_commands": []},
                               steps=STEPS,
                               clock=LogicalClock(BASE_MS + 1000)))
        exceeded = [r for r in mgr.sysj.records
                    if r["type"] == QUOTA_EXCEEDED]
        self.assertEqual(len(exceeded), 1)
        self.assertEqual(exceeded[0]["payload"]["project"], None)

    def test_under_quota_runs_normally(self):
        mgr = RunManager(self.runs, max_workers=1, project_quota_tokens=10 ** 9)
        mgr.submit(RunSpec(goal="g", run_id="r1",
                           capabilities={"allow_commands": []}, steps=STEPS,
                           clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()
        self.assertEqual(outcomes["r1"], "finished")

    def test_no_quota_unchanged(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="g", run_id="r1",
                           capabilities={"allow_commands": []}, steps=STEPS,
                           clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()
        self.assertEqual(outcomes["r1"], "finished")
        self.assertFalse(any(r["type"] == QUOTA_EXCEEDED
                             for r in mgr.sysj.records))

    def test_fifo_fairness_order(self):
        mgr = RunManager(self.runs, max_workers=1)
        for i in range(4):
            mgr.submit(RunSpec(goal=f"g{i}", run_id=f"f{i}",
                               capabilities={"allow_commands": []},
                               steps=[{"kind": "final",
                                       "answer": f"done {i}"}],
                               clock=LogicalClock(BASE_MS)))
        mgr.run_all(max_workers=1)
        order = [r["payload"]["run_id"] for r in mgr.sysj.records
                 if r["type"] == "sched.dequeued"]
        self.assertEqual(order, ["f0", "f1", "f2", "f3"])


if __name__ == "__main__":
    unittest.main()
