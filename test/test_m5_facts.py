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

from ledger import LogicalClock  # noqa: E402
from registry import Registry  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8908
BODY = b"<html>fact-cache fixture</html>"


class _Fixture(BaseHTTPRequestHandler):
    count = 0

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, *args):
        pass


class TestFactsAsArtifacts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT), _Fixture)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _fetch_run(self, run_id):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="observe", run_id=run_id,
            capabilities={"allow_domains": [f"127.0.0.1:{PORT}"],
                          "trust": {"web": "verify"}},
            steps=[{"kind": "intent", "intent": {
                "kind": "fetch_url", "url": f"http://127.0.0.1:{PORT}/p"}},
                {"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_second_run_verifies_via_fact_cache(self):
        self._fetch_run("first")
        recs = self._fetch_run("second")
        verdicts = [r["payload"] for r in recs if r["type"] == "claim.verdict"]
        self.assertEqual(verdicts[0]["verdict"], "verified")
        self.assertEqual(verdicts[0]["method"], "fact-cache")
        facts = Registry(self.runs).all("fact")
        self.assertEqual(len(facts), 1)

    def test_facts_survive_independent_registries_on_disk(self):
        self._fetch_run("first")
        # a brand-new Registry instance over the same dir sees the fact
        facts = Registry(self.runs).all("fact")
        self.assertEqual(facts[0]["content"]["claim_id"].startswith("sha256:"),
                         True)
        self.assertEqual(facts[0]["content"]["method"], "spot_reexec")

    def test_registry_rejects_unknown_fact_operations(self):
        registry = Registry(self.runs)
        with self.assertRaises(ValueError):
            registry.register("not-a-kind", "x", {}, "run-1")


if __name__ == "__main__":
    unittest.main()
