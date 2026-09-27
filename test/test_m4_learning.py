import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from agent import Agent  # noqa: E402
from distiller import mine_skill  # noqa: E402
from ledger import LogicalClock  # noqa: E402
from learning import cost_curve  # noqa: E402
from model import CannedModel  # noqa: E402
from profiler import profile_journal  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def greeting_steps(name):
    steps = [{"kind": "intent", "intent": {
        "kind": "write_file", "path": f"{name}-{i}.txt", "content": "hello"}}
        for i in range(1, 6)]
    steps.append({"kind": "final", "answer": "task complete"})
    return steps


def manual_agent_run(mgr, run_id, name):
    mgr.submit(RunSpec(goal="greet someone", run_id=run_id,
                       capabilities={"allow_commands": []},
                       model=CannedModel(greeting_steps(name)),
                       clock=LogicalClock(BASE_MS)))
    return mgr.run_all()


class TestLearningCurve(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def _profile(self, run_id):
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            records = [json.loads(line) for line in f if line.strip()]
        return profile_journal(records), records

    def test_decay_after_distillation(self):
        # two manual runs of the same shape -> distill -> skill
        manual_a = manual_agent_run(self.mgr, "manual-a", "a.txt")
        manual_b = manual_agent_run(self.mgr, "manual-b", "b.txt")
        sources = []
        for run_id in ("manual-a", "manual-b"):
            with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
                records = [json.loads(line) for line in f if line.strip()]
            sources.append({"run_id": run_id, "records": records})
        skill = mine_skill(sources)
        self.assertIsNotNone(skill)
        self.assertEqual(len(skill["params"]), 5)  # five diverging paths
        self.mgr.registry.register("skill", "greet", skill, created_by="miner")

        # the task again, manually...
        manual_agent_run(self.mgr, "manual-c", "c")
        # ...and once via the skill
        self.mgr.submit(RunSpec(
            goal="greet someone", run_id="skilled",
            capabilities={"allow_skills": ["greet"]},
            steps=[{"kind": "intent", "intent": {
                "kind": "skill.run", "skill_name": "greet",
                "params": {f"p{i}": f"d-{i}.txt" for i in range(1, 6)}}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()

        manual_report, manual_records = self._profile("manual-c")
        skill_report, skill_records = self._profile("skilled")
        curve = cost_curve(manual_report, skill_report)

        # same effects: both runs wrote the same file shapes
        def effects(recs):
            return sorted(
                r["payload"]["receipt"].get("path")
                for r in recs if r["type"] == "effect.executed"
                and r["payload"]["receipt"]["kind"] == "write_file")
        manual_paths = [p for p in effects(manual_records) if p]
        skill_inner = [r for r in skill_records
                       if r["type"] == "intent.proposed"
                       and r["payload"]["intent_id"].startswith("skill-")]
        # the skill wrote the same five paths via one invocation
        self.assertEqual(len(skill_inner), 5)
        for i in range(1, 6):
            self.assertTrue(os.path.isfile(os.path.join(
                self.runs, "skilled", "workspace", f"d-{i}.txt")))
        self.assertEqual(curve["manual_turns"], 6)
        self.assertEqual(curve["skill_turns"], 2)
        self.assertLess(curve["decay_ratio"], 0.5)

    def test_cost_curve_handles_missing_usage(self):
        empty = {"available": False, "totals": {}, "turns": 0}
        curve = cost_curve(empty, empty)
        self.assertIsNone(curve["decay_ratio"])

    def test_cli_cost_curve_exits_zero(self):
        import subprocess
        manual_agent_run(self.mgr, "m1", "x.txt")
        manual_agent_run(self.mgr, "m2", "y.txt")
        result = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py"),
             "cost-curve",
             os.path.join(self.runs, "m1", "journal.jsonl"),
             os.path.join(self.runs, "m2", "journal.jsonl")],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0)
        self.assertIn("decay_ratio", result.stdout)


if __name__ == "__main__":
    unittest.main()
