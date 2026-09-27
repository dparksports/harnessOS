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
from profiler import profile_journal  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def seed_prior_journal(runs, run_id):
    os.makedirs(os.path.join(runs, run_id), exist_ok=True)
    recs = [
        {"v": 1, "seq": 0, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "run.started", "payload": {"run_id": run_id,
         "goal": "write the alpha greeting file"}},
        {"v": 1, "seq": 1, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "effect.executed", "payload": {"run_id": run_id,
         "intent_id": "i-1", "receipt": {"kind": "write_file",
         "path": "alpha-greeting.txt", "bytes_written": 21}}},
        {"v": 1, "seq": 2, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "run.finished", "payload": {"run_id": run_id,
         "answer": "alpha done"}},
    ]
    with open(os.path.join(runs, run_id, "journal.jsonl"), "w") as f:
        for rec in recs:
            f.write(json.dumps(rec, sort_keys=True) + "\n")


class TestRecall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        seed_prior_journal(self.runs, "alpha")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, run_id, capabilities):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="write a greeting file", run_id=run_id,
            capabilities=capabilities,
            steps=[{"kind": "intent", "intent": {
                "kind": "write_file", "path": "out.txt", "content": "x"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_allow_memory_produces_memory_section_and_recall_effect(self):
        recs = self._run("runner", {"allow_memory": True,
                                    "allow_commands": []})
        turns = [r for r in recs if r["type"] == "model.turn"]
        self.assertIn("[MEMORY]", turns[0]["payload"]["context"])
        self.assertIn("alpha-greeting.txt", turns[0]["payload"]["context"])
        recall_effects = [r for r in recs if r["type"] == "effect.executed"
                          and r["payload"]["receipt"]["kind"]
                          == "memory_recall"]
        self.assertEqual(len(recall_effects), len(turns))
        verify_chain(recs)

    def test_without_grant_no_memory_section(self):
        recs = self._run("plain", {"allow_commands": []})
        turns = [r for r in recs if r["type"] == "model.turn"]
        self.assertNotIn("[MEMORY]", turns[0]["payload"]["context"])
        self.assertFalse(any(r["type"] == "effect.executed"
                             and r["payload"]["receipt"]["kind"]
                             == "memory_recall" for r in recs))

    def test_monitor_denies_without_grant(self):
        result = decide({"kind": "memory.recall", "query": "q"}, {})
        self.assertEqual(result["decision"], "deny")

    def test_profiler_attributes_memory_category(self):
        recs = self._run("runner", {"allow_memory": True,
                                    "allow_commands": []})
        report = profile_journal(recs)
        self.assertTrue(report["available"])
        self.assertIn("[MEMORY]", report["category_totals"])


if __name__ == "__main__":
    unittest.main()
