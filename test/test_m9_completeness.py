import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from protocol import (CLAIM_OBSERVED, CLAIM_VERDICT, INTENT_ASKED,
                      RUN_SPAWNED, RUN_WAITING)  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8909
BODY = b"<html>completeness fixture</html>"


class _Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, *args):
        pass


class TestAskBranchCompleteness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), _Fixture)
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        self.mgr = RunManager(self.runs, max_workers=1)
        self.mgr.registry.register("dataset", "ds", {"rows": []}, "prep")
        self.mgr.registry.register("skill", "spawn-skill", {
            "steps": [{"kind": "intent", "intent": {
                "kind": "spawn_run", "child_goal": "approved child",
                "child_capabilities": {},
                "child_steps": [{"kind": "final", "answer": "c"}]}},
                {"kind": "final", "answer": "spawned"}],
            "required_capabilities": {"allow_commands": [],
                                      "allow_read_paths": [],
                                      "allow_domains": []},
            "params": []}, "trainer")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _run(self, run_id, steps):
        self.mgr.submit(RunSpec(goal="g", run_id=run_id,
                                capabilities={
                                    "allow_domains":
                                    [f"127.0.0.1:{PORT}"],
                                    "allow_skills": ["spawn-skill"],
                                    "ask_on": {"intents": ["fetch_url"],
                                               "claims": True}},
                                steps=steps,
                                clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_ask_approved_fetch_claim_can_park_then_verify(self):
        self.mgr.submit(RunSpec(
            goal="g", run_id="two-ask",
            capabilities={"allow_domains": [],
                          "ask_on": {"intents": ["fetch_url"],
                                     "claims": True}},
            steps=[{"kind": "intent", "intent": {
                "kind": "fetch_url", "url": f"http://127.0.0.1:{PORT}/p"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        recs = self._records("two-ask")
        self.assertTrue(any(r["type"] == INTENT_ASKED for r in recs))
        # approve the intent ask, resume → the claim ask parks the run
        self._decide(os.path.join(self.runs, "approvals",
                                  "two-ask.intent-1.ask.json"), True)
        self.mgr.submit(RunSpec(
            goal="g", run_id="two-ask",
            capabilities={"allow_domains": [],
                          "ask_on": {"intents": ["fetch_url"],
                                     "claims": True}},
            steps=[{"kind": "intent", "intent": {
                "kind": "fetch_url", "url": f"http://127.0.0.1:{PORT}/p"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        outcomes = self.mgr.run_all()
        self.assertEqual(outcomes["two-ask"], "waiting")
        recs = self._records("two-ask")
        verdicts = [r["payload"] for r in recs if r["type"] == CLAIM_VERDICT]
        self.assertEqual(verdicts[-1]["verdict"], "quarantined")
        # stage 2: approve the claim ask → content verified
        claim_ask = os.path.join(self.runs, "approvals",
                                 "two-ask.claim-"
                                 + verdicts[-1]["claim_id"][:16]
                                 + ".ask.json")
        self._decide(claim_ask, True)
        self.mgr.submit(RunSpec(
            goal="g", run_id="two-ask",
            capabilities={"allow_domains": [],
                          "ask_on": {"intents": ["fetch_url"],
                                     "claims": True}},
            steps=[{"kind": "intent", "intent": {
                "kind": "fetch_url", "url": f"http://127.0.0.1:{PORT}/p"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        recs = self._records("two-ask")
        verdicts = [r["payload"] for r in recs if r["type"] == CLAIM_VERDICT]
        self.assertEqual(verdicts[-1]["verdict"], "verified")
        self.assertEqual(verdicts[-1]["method"], "human-approved")

    def _records(self, run_id):
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def _decide(self, ask_file, approved):
        with open(ask_file) as f:
            ask = json.load(f)
        ask["decision"] = {"approved": approved, "by": "operator"}
        with open(ask_file, "w") as f:
            json.dump(ask, f)

    def test_ask_approved_spawn_journals_lineage(self):
        self.mgr.submit(RunSpec(
            goal="approved spawn", run_id="ask-spawn",
            capabilities={"allow_skills": ["spawn-skill"],
                          "allow_spawn": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "skill.run", "skill_name": "spawn-skill",
                "params": {}}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        recs = self._records("ask-spawn")
        spawned = [r for r in recs if r["type"] == RUN_SPAWNED]
        self.assertEqual(len(spawned), 1)
        verify_chain(recs)

    def test_process_stdout_is_not_a_claim(self):
        os.makedirs(os.path.join(self.runs, "proc"), exist_ok=True)
        runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(runs, exist_ok=True)
        mgr = RunManager(runs, max_workers=1)
        mgr.submit(RunSpec(goal="g", run_id="proc",
                           capabilities={"allow_commands": ["echo"]},
                           steps=[{"kind": "intent", "intent": {
                               "kind": "run_command",
                               "argv": ["echo", "hello"]}},
                               {"kind": "final", "answer": "d"}],
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(runs, "proc", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        self.assertFalse(any(r["type"] == CLAIM_OBSERVED for r in recs))


if __name__ == "__main__":
    unittest.main()
