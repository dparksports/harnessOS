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


def run_cli(args, cwd=REPO):
    return subprocess.run(
        [sys.executable, os.path.join(REPO, "src", "cli.py")] + args,
        capture_output=True, text=True, timeout=60, cwd=cwd)


class TestConsole(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="console demo", run_id="console-run",
            capabilities={"allow_commands": ["echo"]},
            steps=[{"kind": "intent", "intent": {
                "kind": "write_file", "path": "note.txt", "content": "hi"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()

    def tearDown(self):
        self.tmp.cleanup()

    def test_ps_lists_run(self):
        result = run_cli(["ps", self.runs])
        self.assertEqual(result.returncode, 0)
        self.assertIn("console-run", result.stdout)
        self.assertIn("finished", result.stdout)

    def test_logs_renders_journal(self):
        result = run_cli(["logs", os.path.join(self.runs, "console-run")])
        self.assertEqual(result.returncode, 0)
        self.assertIn("console demo", result.stdout)

    def test_cat_prints_artifact_and_refuses_escape(self):
        ok = run_cli(["cat", os.path.join(self.runs, "console-run"),
                      "note.txt"])
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(ok.stdout.strip(), "hi")
        bad = run_cli(["cat", os.path.join(self.runs, "console-run"),
                       "../../etc/passwd"])
        self.assertNotEqual(bad.returncode, 0)

    def test_grant_applies_to_next_run(self):
        grant = run_cli(["grant", self.runs, "next-run",
                         json.dumps({"allow_commands": ["echo"]})])
        self.assertEqual(grant.returncode, 0)
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="use granted echo", run_id="next-run",
            capabilities={"allow_commands": []},
            steps=[{"kind": "intent", "intent": {
                "kind": "run_command", "argv": ["echo", "granted"]}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, "next-run", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        admitted = next(r for r in recs if r["type"] == "intent.admitted")
        self.assertEqual(admitted["payload"]["capability"], "command:echo")

    def test_revoke_removes_from_next_run_view(self):
        run_cli(["grant", self.runs, "revoked-run",
                 json.dumps({"allow_commands": ["echo"]})])
        revoke = run_cli(["revoke", self.runs, "revoked-run",
                          "allow_commands"])
        self.assertEqual(revoke.returncode, 0)
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="post revoke", run_id="revoked-run",
            capabilities={"allow_commands": []},
            steps=[{"kind": "intent", "intent": {
                "kind": "run_command", "argv": ["echo", "x"]}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, "revoked-run",
                               "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertIn("not in allow_commands", denial["payload"]["reason"])


if __name__ == "__main__":
    unittest.main()
