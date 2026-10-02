import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from auto import auto_tune_budgets, auto_chaos_scenarios, auto_verify_skill
from ledger import LogicalClock  # noqa: F401
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "out.txt", "content": "x"}},
    {"kind": "final", "answer": "done"}]


class TestAutoTune(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="g", run_id="tuned", capabilities={},
                           steps=STEPS,
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()

    def tearDown(self):
        self.tmp.cleanup()

    def test_auto_tune_returns_suggestions(self):
        from auto import auto_tune_budgets
        suggestions = auto_tune_budgets(self.runs, None)
        self.assertIn("tuned", suggestions)
        self.assertGreater(suggestions["tuned"], 0)


class TestAutoChaos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_auto_chaos_scenarios(self):
        from auto import auto_chaos_scenarios
        for name in ("c1", "c2"):
            d = os.path.join(self.runs, name)
            os.makedirs(d, exist_ok=True)
            entries = [
                {"v": 1, "seq": 0, "ts": "t", "hash": "h" * 64,
                 "prev": "0" * 64, "type": "effect.executed",
                 "payload": {"run_id": name, "intent_id": f"i-{name}",
                 "receipt": {"kind": "write_file", "path": f"{name}.txt",
                 "bytes_written": 5}}},
                {"v": 1, "seq": 1, "ts": "t", "hash": "h" * 64,
                 "prev": "0" * 64, "type": "run.finished",
                 "payload": {"run_id": name, "answer": "done"}}]
            with open(os.path.join(d, "journal.jsonl"), "w") as f:
                for e in entries:
                    f.write(json.dumps(e) + "\n")
        scenarios = auto_chaos_scenarios(self.runs)
        self.assertGreaterEqual(len(scenarios), 2)
        self.assertTrue(all("effects" in s for s in scenarios))


class TestSkillGates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.reg = Registry(self.runs) if False else __import__(
            "registry", fromlist=["Registry"]).Registry(self.runs)

    def tearDown(self):
        self.tmp.cleanup()

    def test_skill_auto_verify(self):
        from auto import auto_verify_skill
        skill = {"steps": [{"kind": "final", "answer": "greeted"}],
                 "required_capabilities": {"allow_commands": [],
                                           "allow_read_paths": [],
                                           "allow_domains": []},
                 "params": []}
        self.reg.register("skill", "verify-me", skill, "trainer")
        result = auto_verify_skill(self.reg, "verify-me", self.runs)
        self.assertTrue(result["verified"])
        report = self.reg.by_name("skill-verify:verify-me")
        self.assertIsNotNone(report)


if __name__ == "__main__":
    unittest.main()
