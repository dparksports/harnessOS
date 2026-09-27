import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from protocol import (  # noqa: E402
    DECISION_HUMAN, INTENT_ASKED, RUN_WAITING,
)
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8906
BODY = b"<html>the approval fixture body</html>"


class _Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, *args):
        pass


class TestApprovalQueue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), _Fixture)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.mgr = RunManager(self.runs, max_workers=1)
        self.fetch_intent = {"kind": "fetch_url",
                             "url": f"http://ungranted.example:{PORT}/p"}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _submit(self, run_id):
        self.mgr.submit(RunSpec(
            goal="fetch an ungranted domain", run_id=run_id,
            capabilities={"allow_domains": [],
                          "ask_on": {"intents": ["fetch_url"]}},
            steps=[{"kind": "intent", "intent": self.fetch_intent},
                   {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))

    def _records(self, run_id):
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def _ask_file(self, run_id):
        adir = os.path.join(self.runs, "approvals")
        return os.path.join(adir, f"{run_id}.intent-1.ask.json")

    def test_ask_suspends_run_with_pending_file(self):
        self._submit("waiter")
        outcomes = self.mgr.run_all()
        self.assertEqual(outcomes["waiter"], "waiting")
        recs = self._records("waiter")
        self.assertTrue(any(r["type"] == INTENT_ASKED for r in recs))
        self.assertTrue(any(r["type"] == RUN_WAITING for r in recs))
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))
        self.assertTrue(os.path.isfile(self._ask_file("waiter")))

    def test_approval_resumes_and_executes(self):
        self._submit("resumed")
        self.mgr.run_all()
        ask_file = self._ask_file("resumed")
        result = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py"),
             "approve", ask_file],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0)
        self._submit("resumed")  # a waiting run is re-scheduled to resume
        self.mgr.run_all()
        recs = self._records("resumed")
        admitted = next(r for r in recs if r["type"] == "intent.admitted")
        self.assertEqual(admitted["payload"]["capability"], "human-approved")
        effects = [r for r in recs if r["type"] == "effect.executed"]
        self.assertEqual(len(effects), 1)
        self.assertEqual(effects[0]["payload"]["receipt"]["kind"],
                         "fetch_url")
        # the human decision is journaled in the system ledger (read from
        # disk — the CLI appends through its own process)
        with open(os.path.join(self.runs, "system.journal.jsonl")) as f:
            sysj = [json.loads(line) for line in f if line.strip()]
        self.assertTrue(any(r["type"] == DECISION_HUMAN for r in sysj))
        verify_chain(sysj)
        verify_chain(self.mgr.sysj.records)

    def test_rejection_denies_with_human_reason(self):
        self._submit("rejected-run")
        self.mgr.run_all()
        with open(self._ask_file("rejected-run")) as f:
            ask = json.load(f)
        ask["decision"] = {"approved": False, "by": "operator"}
        with open(self._ask_file("rejected-run"), "w") as f:
            json.dump(ask, f)
        self._submit("rejected-run")  # re-schedule to resume
        self.mgr.run_all()
        recs = self._records("rejected-run")
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertEqual(denial["payload"]["reason"], "rejected by human")
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))

    def test_undecided_ask_still_waits(self):
        self._submit("undecided")
        self.mgr.run_all()
        self._submit("undecided")  # re-schedule while still undecided
        outcomes = self.mgr.run_all()
        self.assertEqual(outcomes["undecided"], "waiting")

    def test_cli_approvals_lists_and_decides(self):
        self._submit("cli-run")
        self.mgr.run_all()
        ask_file = self._ask_file("cli-run")
        result = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py"),
             "approvals", self.runs],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0)
        self.assertIn("cli-run", result.stdout)
        result = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py"),
             "approve", ask_file],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0)
        self._submit("cli-run")  # re-schedule to resume after approval
        outcomes = self.mgr.run_all()
        self.assertEqual(outcomes["cli-run"], "finished")


if __name__ == "__main__":
    unittest.main()
