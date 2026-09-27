import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "out.txt", "content": "x"}},
    {"kind": "final", "answer": "done"}]


class TestTurnCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def _submit(self, run_id, caps):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="g", run_id=run_id, capabilities=caps,
                           steps=STEPS, clock=LogicalClock(BASE_MS)))
        return mgr, mgr.run_all()

    def test_second_run_hits_cache(self):
        caps = {"allow_commands": [], "cache_policy": {"persist": True}}
        self._submit("cached-a", caps)
        mgr_b, outcomes = self._submit("cached-b", caps)
        self.assertEqual(outcomes["cached-b"], "finished")
        with open(os.path.join(self.runs, "cached-b", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        turns = [r["payload"] for r in recs if r["type"] == "model.turn"]
        self.assertTrue(all(t.get("cached") for t in turns))
        self.assertTrue(all(t["usage"]["input_tokens"] == 0
                            and t["usage"]["output_tokens"] == 0
                            for t in turns))

    def test_context_change_misses(self):
        caps = {"allow_commands": [], "cache_policy": {"persist": True}}
        self._submit("cached-a", caps)
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="a DIFFERENT goal", run_id="different",
                           capabilities=caps, steps=STEPS,
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, "different", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        turns = [r["payload"] for r in recs if r["type"] == "model.turn"]
        self.assertFalse(any(t.get("cached") for t in turns))

    def test_no_policy_unchanged_behavior(self):
        mgr, outcomes = self._submit("plain", {"allow_commands": []})
        with open(os.path.join(self.runs, "plain", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        self.assertFalse(any("cached" in r["payload"]
                             for r in recs if r["type"] == "model.turn"))
        self.assertFalse(os.path.exists(os.path.join(
            self.runs, "turn-cache.json")))

    def test_caching_preserves_determinism(self):
        caps = {"allow_commands": [], "cache_policy": {"persist": True}}
        self._submit("det-a", caps)
        self._submit("det-b", caps)
        with open(os.path.join(self.runs, "det-a", "journal.jsonl")) as f1, \
                open(os.path.join(self.runs, "det-b", "journal.jsonl")) as f2:
            # deterministic canned runs: identical turn responses and usage
            # patterns (timestamps differ; responses/usage identical)
            turns_a = [json.loads(l) for l in f1 if "model.turn" in l]
            turns_b = [json.loads(l) for l in f2 if "model.turn" in l]
        self.assertEqual([t["payload"]["response"] for t in turns_a],
                         [t["payload"]["response"] for t in turns_b])


if __name__ == "__main__":
    unittest.main()
