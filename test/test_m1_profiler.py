import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from agent import Agent  # noqa: E402
from ledger import LogicalClock  # noqa: E402
from model import CannedModel  # noqa: E402
from profiler import MARKERS, profile_journal  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def build_run_records():
    tmp = tempfile.TemporaryDirectory()
    steps = [{"kind": "intent", "intent": {
        "kind": "write_file", "path": f"f{i}.txt", "content": "x" * 40}}
        for i in range(3)]
    steps.append({"kind": "final", "answer": "done"})
    agent = Agent(
        journal_path=os.path.join(tmp.name, "journal.jsonl"),
        run_id="prof", goal="write three files",
        capabilities={"allow_commands": []}, model=CannedModel(steps),
        workspace=os.path.join(tmp.name, "ws"), clock=LogicalClock(BASE_MS))
    agent.run()
    records = list(agent.journal.records)
    tmp.cleanup()
    return records


class TestProfiler(unittest.TestCase):
    def test_real_run_totals_match_journal(self):
        records = build_run_records()
        report = profile_journal(records)
        self.assertTrue(report["available"])
        turns = [r for r in records if r["type"] == "model.turn"]
        self.assertEqual(report["totals"]["in"],
                         sum(t["payload"]["usage"]["input_tokens"]
                             for t in turns))
        self.assertEqual(report["totals"]["out"],
                         sum(t["payload"]["usage"]["output_tokens"]
                             for t in turns))
        self.assertEqual(report["effects"], 3)
        self.assertEqual(report["turns"], 4)

    def test_input_tokens_non_decreasing_context_growth(self):
        records = build_run_records()
        report = profile_journal(records)
        inputs = [t["in"] for t in report["per_turn"]]
        for a, b in zip(inputs, inputs[1:]):
            self.assertLessEqual(a, b)

    def test_top_lever_is_the_fastest_growing_category(self):
        context0 = "[GOAL]\ng\n[CAPABILITIES]\n{}\n[RESULTS]\n\n[HISTORY]\nabc"
        context1 = ("[GOAL]\ng\n[CAPABILITIES]\n{}\n[RESULTS]\n"
                    "longer results line here\n[HISTORY]\nabc\ndef")
        records = [
            {"v": 1, "seq": 0, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
             "type": "model.turn",
             "payload": {"run_id": "r", "index": 0, "response": {},
                         "context": context0,
                         "usage": {"input_tokens": 10, "output_tokens": 2}}},
            {"v": 1, "seq": 1, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
             "type": "model.turn",
             "payload": {"run_id": "r", "index": 1, "response": {},
                         "context": context1,
                         "usage": {"input_tokens": 30, "output_tokens": 2}}},
        ]
        report = profile_journal(records)
        self.assertTrue(report["available"])
        self.assertIn(report["top_lever"], MARKERS)
        self.assertEqual(report["top_lever"], "[RESULTS]")
        self.assertEqual(report["totals"], {"in": 40, "out": 4})

    def test_graceful_without_usage_data(self):
        records = [{"v": 1, "seq": 0, "ts": "t", "hash": "h" * 64,
                    "prev": "0" * 64, "type": "model.turn",
                    "payload": {"run_id": "r", "index": 0, "response": {}}}]
        report = profile_journal(records)
        self.assertFalse(report["available"])
        self.assertIn("no usage data", report["reason"])


if __name__ == "__main__":
    unittest.main()
