import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from agent import Agent  # noqa: E402
from context import assert_stable, build_context  # noqa: E402
from ledger import LogicalClock  # noqa: E402
from model import CannedModel  # noqa: E402
from profiler import prefix_share, profile_journal  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": f"f{i}.txt", "content": "x" * 40}}
    for i in range(3)]
STEPS.append({"kind": "final", "answer": "done"})


def build_run():
    tmp = tempfile.TemporaryDirectory()
    agent = Agent(journal_path=os.path.join(tmp.name, "journal.jsonl"),
                  run_id="prefix", goal="write three files",
                  capabilities={"allow_commands": []},
                  model=CannedModel(STEPS),
                  workspace=os.path.join(tmp.name, "ws"),
                  clock=LogicalClock(BASE_MS))
    agent.run()
    records = list(agent.journal.records)
    tmp.cleanup()
    return records


class TestPrefixDiscipline(unittest.TestCase):
    def test_consecutive_turns_share_prefix(self):
        records = build_run()
        report = prefix_share(records)
        self.assertEqual(report["turns"], 3)
        self.assertGreater(report["mean"], 0.6)
        for share in report["per_turn"]:
            self.assertGreater(share, 0.3)

    def test_assert_stable_passes_for_identical_state(self):
        records = build_run()
        turns = [r for r in records if r["type"] == "model.turn"]
        contexts = [r["payload"]["context"] for r in turns]
        assert_stable(contexts[0], contexts[0])
        # rebuild from the journal prefix as of turn 0 — same state, same
        # assembly
        rebuilt = build_context(records[:turns[0]["seq"] + 1],
                                "write three files", {"allow_commands": []})
        assert_stable(contexts[0], rebuilt)

    def test_assert_stable_fails_on_divergence(self):
        with self.assertRaises(ValueError):
            assert_stable("[GOAL]\na", "[GOAL]\nb")

    def test_profiler_reports_prefix_share(self):
        report = profile_journal(build_run())
        self.assertIsNotNone(report["prefix_share"])
        self.assertGreater(report["prefix_share"], 0.6)


if __name__ == "__main__":
    unittest.main()
