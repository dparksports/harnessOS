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
from scheduler import RunManager  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8912


class _MutableFixture(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.server.body
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


READONLY_MANIFEST = {
    "name": "research-ro", "version": "1.0", "inputs": [], "readonly": True,
    "steps": [{"name": "fetch", "kind": "intents", "intents": [
        {"kind": "fetch_url", "url": f"http://127.0.0.1:{PORT}/report"}]}],
    "capabilities_required": {"allow_domains": [f"127.0.0.1:{PORT}"],
                              "trust": {"web": "verify"}},
    "outputs": [],
}


class TestReadonlyReplay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT),
                                          _MutableFixture)
        self.server.body = b"<html>report v1</html>"
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
        self.registry = RunManager(self.runs).registry
        self.registry.register("workflow", "research-ro",
                               READONLY_MANIFEST, "prep")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _run(self, run_id):
        mgr = RunManager(self.runs, max_workers=1)
        run = mgr.run_workflow("research-ro", {}, parent_run_id=run_id)
        mgr.run_all()
        return run, mgr

    def test_replay_on_unchanged_inputs(self):
        self._run("ro-1")
        run2, _ = self._run("ro-2")
        recs = [json.loads(l) for l in
                open(os.path.join(self.runs, run2, "journal.jsonl"))
                if l.strip()]
        replayed = next(r for r in recs if r["type"] == "run.replayed")
        self.assertEqual(replayed["payload"]["of_run_id"],
                         "ro-1.wf-research-ro-44136fa355b3")
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))
        finished = next(r for r in recs if r["type"] == "run.finished")
        self.assertIn("replayed", finished["payload"]["answer"])
        verify = [json.loads(l) for l in
                  open(os.path.join(self.runs, run2, "journal.jsonl"))
                  if l.strip()]
        from ledger import verify_chain
        verify_chain(verify)

    def test_changed_input_misses_cache(self):
        self._run("ro-1")
        self.server.body = b"<html>report v2 CHANGED</html>"
        run3, mgr = self._run("ro-3")
        recs = [json.loads(l) for l in
                open(os.path.join(self.runs, run3, "journal.jsonl"))
                if l.strip()]
        self.assertFalse(any(r["type"] == "run.replayed" for r in recs))
        self.assertTrue(any(r["type"] == "effect.executed" for r in recs))
        # a new fact for the new content was published (fresh content hash)
        facts = mgr.registry.all("fact")
        hashes = {f["content"].get("content_sha256") for f in facts}
        self.assertGreaterEqual(len(hashes), 2)  # v1 and v2 bodies differ

    def test_mutating_manifest_cannot_be_readonly(self):
        bad = {**READONLY_MANIFEST, "readonly": True, "steps": [
            {"name": "w", "kind": "intents", "intents": [
                {"kind": "write_file", "path": "x", "content": "y"}]}]}
        from manifest import validate_manifest
        with self.assertRaises(ValueError):
            validate_manifest(bad)


if __name__ == "__main__":
    unittest.main()
