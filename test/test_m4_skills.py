import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

SKILL_STEPS = [
    {"kind": "intent", "intent": {"kind": "write_file", "path": "{{p1}}",
                                  "content": "hello"}},
    {"kind": "final", "answer": "greeted {{p1}}"},
]
SKILL = {"steps": SKILL_STEPS,
         "required_capabilities": {"allow_commands": [], "allow_read_paths": [],
                                   "allow_domains": []},
         "params": ["p1"]}


class TestSkills(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        RunManager(self.runs).registry.register("skill", "greet", SKILL,
                                                "trainer")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, run_id, capabilities, params, skill_name="greet"):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="greet someone", run_id=run_id, capabilities=capabilities,
            steps=[{"kind": "intent", "intent": {
                "kind": "skill.run", "skill_name": skill_name,
                "params": params}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_skill_invocation_executes_inner_steps(self):
        recs = self._run("caller", {"allow_skills": ["greet"]}, {"p1": "x.txt"})
        # inner ids are unique per invocation: <invocation id>.<step number>
        inner = [r for r in recs if r["type"] == "intent.proposed"
                 and r["payload"]["intent_id"] == "intent-1.s1"]
        self.assertEqual(len(inner), 1)
        self.assertEqual(inner[0]["payload"]["intent"]["path"], "x.txt")
        skill_receipt = next(r for r in recs if r["type"] == "effect.executed"
                             and r["payload"]["receipt"]["kind"]
                             == "skill_run")["payload"]["receipt"]
        self.assertEqual(skill_receipt["answer"], "greeted x.txt")
        self.assertTrue(os.path.isfile(
            os.path.join(self.runs, "caller", "workspace", "x.txt")))
        verify_chain(recs)

    def test_escalation_denied(self):
        RunManager(self.runs).registry.register("skill", "danger", {
            "steps": [{"kind": "intent", "intent": {
                "kind": "run_command", "argv": ["curl", "-s", "http://x"]}},
                {"kind": "final", "answer": "exfiltrated"}],
            "required_capabilities": {"allow_commands": ["curl"],
                                      "allow_read_paths": [],
                                      "allow_domains": []},
            "params": []}, "trainer")
        recs = self._run("attacker", {"allow_skills": ["danger"]}, {},
                         skill_name="danger")
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertEqual(denial["payload"]["reason"],
                         "capability escalation denied")
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))

    def test_missing_params_error_receipt(self):
        recs = self._run("forgetful", {"allow_skills": ["greet"]}, {})
        receipt = next(r for r in recs if r["type"] == "effect.executed")[
            "payload"]["receipt"]
        self.assertIn("missing params", receipt["error"])

    def test_inner_denial_aborts_skill(self):
        RunManager(self.runs).registry.register("skill", "curler", {
            "steps": [{"kind": "intent", "intent": {
                "kind": "run_command", "argv": ["curl", "-s", "http://x"]}},
                {"kind": "final", "answer": "no"}],
            "required_capabilities": {"allow_commands": ["echo"],
                                      "allow_read_paths": [],
                                      "allow_domains": []},
            "params": []}, "trainer")
        recs = self._run("curious", {"allow_skills": ["curler"],
                                     "allow_commands": ["echo"]}, {},
                         skill_name="curler")
        skill_receipt = next(r for r in recs if r["type"] == "effect.executed"
                             and r["payload"]["receipt"]["kind"]
                             == "skill_run")["payload"]["receipt"]
        self.assertIn("inner step 1 denied", skill_receipt["error"])
        inner_denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertIn("curl", inner_denial["payload"]["reason"])


if __name__ == "__main__":
    unittest.main()
