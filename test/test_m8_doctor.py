import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def seed(runs):
    mgr = RunManager(runs, max_workers=1)
    mgr.submit(RunSpec(goal="doctor demo", run_id="doc-run",
                       capabilities={"allow_commands": ["echo"]},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "run_command", "argv": ["echo", "hi"]}},
                           {"kind": "final", "answer": "done"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()


class TestDoctorStats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        seed(self.runs)

    def tearDown(self):
        self.tmp.cleanup()

    def _cli(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py")] + list(args),
            capture_output=True, text=True, timeout=60, cwd=REPO)

    def _mtimes(self):
        out = {}
        for root, dirs, files in os.walk(self.runs):
            for name in files:
                p = os.path.join(root, name)
                out[p] = os.path.getmtime(p)
        return out

    def test_doctor_healthy_exit_zero(self):
        result = self._cli("doctor", self.runs)
        self.assertEqual(result.returncode, 0)
        self.assertIn("all components PASS", result.stdout)

    def test_doctor_detects_corruption(self):
        journal = os.path.join(self.runs, "doc-run", "journal.jsonl")
        with open(journal, "ab") as f:
            f.write(b'{"v":1,"seq":0,"ts":"t","type":"run.started",'
                    b'"payload":{},"prev":"0","hash":"0"}\n')
        result = self._cli("doctor", self.runs)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("doc-run", result.stdout + result.stderr)

    def test_stats_reports_totals(self):
        result = self._cli("stats", self.runs)
        self.assertEqual(result.returncode, 0)
        self.assertIn("tokens", result.stdout)
        self.assertIn("runs by outcome", result.stdout)

    def test_commands_are_read_only(self):
        before = self._mtimes()
        self._cli("doctor", self.runs)
        self._cli("stats", self.runs)
        after = self._mtimes()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
