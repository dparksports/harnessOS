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
from protocol import CLAIM_OBSERVED, CLAIM_VERDICT, claim_id  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8903
BODY = b"<html><title>claims fixture</title>observed body</html>"


class _Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, *args):
        pass


class TestClaims(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), _Fixture)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _fetch_run(self, run_id, capabilities):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="observe a page", run_id=run_id, capabilities=capabilities,
            steps=[{"kind": "intent", "intent": {
                "kind": "fetch_url", "url": f"http://127.0.0.1:{PORT}/p"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_fetch_records_claim_with_provenance(self):
        recs = self._fetch_run("claimer", {
            "allow_domains": [f"127.0.0.1:{PORT}"]})
        observed = [r for r in recs if r["type"] == CLAIM_OBSERVED]
        self.assertEqual(len(observed), 1)
        payload = observed[0]["payload"]
        self.assertEqual(payload["source_kind"], "web")
        self.assertEqual(payload["source_ref"],
                         f"http://127.0.0.1:{PORT}/p")
        expected = claim_id("web", f"http://127.0.0.1:{PORT}/p", BODY.decode())
        self.assertEqual(payload["claim_id"], expected)
        verdict = next(r for r in recs if r["type"] == CLAIM_VERDICT)
        self.assertEqual(verdict["payload"]["verdict"], "quarantined")
        self.assertEqual(verdict["payload"]["method"], "policy-default")
        verify_chain(recs)

    def test_same_body_same_claim_id(self):
        recs_a = self._fetch_run("claimer-a", {
            "allow_domains": [f"127.0.0.1:{PORT}"]})
        recs_b = self._fetch_run("claimer-b", {
            "allow_domains": [f"127.0.0.1:{PORT}"]})
        id_a = next(r for r in recs_a if r["type"] == CLAIM_OBSERVED)[
            "payload"]["claim_id"]
        id_b = next(r for r in recs_b if r["type"] == CLAIM_OBSERVED)[
            "payload"]["claim_id"]
        self.assertEqual(id_a, id_b)

    def test_local_reads_are_not_claims(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="local write and read", run_id="local",
            capabilities={"allow_commands": []},
            steps=[
                {"kind": "intent", "intent": {
                    "kind": "write_file", "path": "mine.txt",
                    "content": "authored by this run"}},
                {"kind": "intent", "intent": {
                    "kind": "read_file", "path": "mine.txt"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, "local", "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        self.assertFalse(any(r["type"] == CLAIM_OBSERVED for r in recs))


if __name__ == "__main__":
    unittest.main()
