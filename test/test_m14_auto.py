import json, os, sys, tempfile, unittest
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from auto import auto_distill
from ledger import LogicalClock
from registry import Registry
from scheduler import RunManager, RunSpec
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "PLACEHOLDER", "content": "x"}},
    {"kind": "final", "answer": "task complete"}]

class TestAutoDistill(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.reg = Registry(self.runs)
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, run_id, path):
        steps = json.loads(json.dumps(STEPS).replace("PLACEHOLDER", path))
        self.mgr.submit(RunSpec(goal="write a file", run_id=run_id,
            capabilities={"allow_commands": []}, steps=steps,
            clock=LogicalClock(BASE_MS)))

    def test_auto_distill_creates_skill_from_similar_runs(self):
        self._run("auto-a", "a.txt")
        self._run("auto-b", "b.txt")
        self.mgr.run_all()
        created = auto_distill(self.runs, self.reg)
        self.assertGreaterEqual(created, 1)
        skills = self.reg.all("skill")
        self.assertGreaterEqual(len(skills), 1)

    def test_no_auto_distill_for_denied_runs(self):
        self.mgr.submit(RunSpec(goal="g", run_id="denied",
            capabilities={"allow_commands": []},
            steps=[{"kind": "intent", "intent": {"kind": "run_command",
                "argv": ["curl", "-s", "http://x"]}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        created = auto_distill(self.runs, self.reg)
        self.assertEqual(created, 0)

if __name__ == "__main__":
    unittest.main()
