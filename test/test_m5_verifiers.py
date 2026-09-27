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
from protocol import CLAIM_VERDICT  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8904


class _FlippyFixture(BaseHTTPRequestHandler):
    def do_GET(self):
        seq = getattr(self.server, "count", 0)
        self.server.count = seq + 1
        bodies = self.server.bodies or []
        body = bodies[min(seq, len(bodies) - 1)] if bodies else b""
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestVerifiers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), _FlippyFixture)
        self.server.bodies = []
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

    def _verdict(self, recs):
        return next(r for r in recs if r["type"] == CLAIM_VERDICT)["payload"]

    def test_stable_source_verifies_via_chain(self):
        self.server.bodies = [b"<html>stable body</html>"]
        recs = self._fetch_run("v", {
            "allow_domains": [f"127.0.0.1:{PORT}"],
            "trust": {"web": "verify"}})
        verdict = self._verdict(recs)
        self.assertEqual(verdict["verdict"], "verified")
        self.assertEqual(verdict["method"], "spot_reexec")
        verify_chain(recs)

    def test_unfaithful_source_rejected(self):
        self.server.bodies = [b"<html>first body</html>",
                              b"<html>SECOND body</html>"]
        recs = self._fetch_run("v", {
            "allow_domains": [f"127.0.0.1:{PORT}"],
            "trust": {"web": "verify"}})
        verdict = self._verdict(recs)
        self.assertEqual(verdict["verdict"], "rejected")
        self.assertEqual(verdict["method"], "spot_reexec")

    def test_quarantine_policy_skips_the_chain(self):
        self.server.bodies = [b"<html>x</html>"]
        recs = self._fetch_run("v", {
            "allow_domains": [f"127.0.0.1:{PORT}"],
            "trust": {"web": "quarantine"}})
        verdict = self._verdict(recs)
        self.assertEqual(verdict["verdict"], "quarantined")
        self.assertEqual(verdict["method"], "policy-default")

    def test_trusted_policy_registered_source(self):
        self.server.bodies = [b"<html>trusted body</html>"]
        recs = self._fetch_run("v", {
            "allow_domains": [f"127.0.0.1:{PORT}"],
            "trust": {"web": "trusted"},
            "trusted_sources": [f"http://127.0.0.1:{PORT}/p"]})
        verdict = self._verdict(recs)
        self.assertEqual(verdict["verdict"], "verified")
        self.assertEqual(verdict["method"], "registered_source")

    def test_trusted_policy_unregistered_stays_quarantined(self):
        self.server.bodies = [b"<html>body</html>"]
        recs = self._fetch_run("v", {
            "allow_domains": [f"127.0.0.1:{PORT}"],
            "trust": {"web": "trusted"}})
        verdict = self._verdict(recs)
        self.assertEqual(verdict["verdict"], "quarantined")

    def test_oversized_content_rejected(self):
        from verifiers import run_chain
        claim = {"source_kind": "web", "source_ref": "http://x"}
        verdict = run_chain("web", claim, "y" * (1024 * 1024 + 10),
                            reobserve=lambda ref: "y", trusted=[])
        self.assertEqual(verdict["verdict"], "rejected")
        self.assertEqual(verdict["method"], "size_sanity")


if __name__ == "__main__":
    unittest.main()
