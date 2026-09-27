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

from context import build_context  # noqa: E402
from ledger import LogicalClock  # noqa: E402
from profiler import MARKERS, profile_journal  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8905
SECRET = "quarantined-body-marker-xyzzy"


class _StableFixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(SECRET.encode())

    def log_message(self, *args):
        pass


def claim_records(intent_id, verdict):
    cid = "sha256:" + "a" * 64
    return [
        {"v": 1, "seq": 9, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "model.turn", "payload": {"run_id": "r", "index": 0,
         "response": {}, "context": "[GOAL]\ng\n[HISTORY]\nh",
         "usage": {"input_tokens": 10, "output_tokens": 2}}},
        {"v": 1, "seq": 10, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "effect.executed", "payload": {"run_id": "r",
         "intent_id": intent_id, "receipt": {"kind": "fetch_url",
         "url": "http://src", "bytes": 10, "content": "the observed body"}}},
        {"v": 1, "seq": 11, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "claim.observed", "payload": {"run_id": "r",
         "claim_id": cid, "intent_id": intent_id, "source_kind": "web",
         "source_ref": "http://src", "bytes": 10}},
        {"v": 1, "seq": 12, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "claim.verdict", "payload": {"run_id": "r",
         "claim_id": cid, "verdict": verdict, "method": "test",
         "details": {}}},
    ]


class TestContextSplit(unittest.TestCase):
    def test_quarantined_claim_withholds_bytes(self):
        records = claim_records("intent-9", "quarantined")
        text = build_context(records, "g", {})
        self.assertIn("[QUARANTINE]", text)
        self.assertIn("content withheld", text)
        self.assertNotIn("http://src", text.split("[QUARANTINE]")[0])

    def test_verified_claim_lands_in_facts(self):
        records = claim_records("intent-9", "verified")
        text = build_context(records, "g", {})
        self.assertIn("[FACTS]", text)
        self.assertIn("verified claim", text)
        self.assertNotIn("[QUARANTINE]\n\n[HISTORY]", text)

    def test_profiler_knows_both_categories(self):
        records = claim_records("intent-9", "verified")
        report = profile_journal(records)
        for marker in ("[FACTS]", "[QUARANTINE]"):
            self.assertIn(marker, report["category_totals"])


class TestRunLevelSplit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), _StableFixture)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _fetch_run(self, run_id, capabilities):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="observe", run_id=run_id, capabilities=capabilities,
            steps=[{"kind": "intent", "intent": {
                "kind": "fetch_url", "url": f"http://127.0.0.1:{PORT}/p"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_verify_policy_content_enters_facts(self):
        recs = self._fetch_run("facts-run", {
            "allow_domains": [f"127.0.0.1:{PORT}"],
            "trust": {"web": "verify"}})
        context = [r for r in recs if r["type"] == "model.turn"][-1][
            "payload"]["context"]
        self.assertIn("[FACTS]", context)
        self.assertIn("verified claim", context)

    def test_default_policy_withholds_body_from_context(self):
        recs = self._fetch_run("quarantine-run", {
            "allow_domains": [f"127.0.0.1:{PORT}"]})
        context = [r for r in recs if r["type"] == "model.turn"][-1][
            "payload"]["context"]
        self.assertIn("[QUARANTINE]", context)
        self.assertIn("content withheld", context)
        self.assertNotIn(SECRET, context)


if __name__ == "__main__":
    unittest.main()
