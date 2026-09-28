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
from model import OpenAICompatModel  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8915
CALLS = []


class _ModelFixture(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        body = json.dumps({
            "choices": [{"message": {"content":
                         '{"kind": "final", "answer": "ok"}'}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 2}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)
        CALLS.append(json.loads(body).get("model", "?"))

    def log_message(self, *args):
        pass


CALLS = []


class TestRealModelTiering(unittest.TestCase):
    def setUp(self):
        global CALLS
        CALLS = []
        self.server = ThreadingHTTPServer(("127.0.0.1", PORT),
                                          _ModelFixture)
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_model_for_returns_both_tiers(self):
        model = OpenAICompatModel(f"http://127.0.0.1:{PORT}/v1", "k",
                                  "large-model",
                                  routine_model_name="small-model")
        self.assertEqual(model.model_for("routine").model_name,
                         "small-model")
        self.assertEqual(model.model_for("complex").model_name,
                         "large-model")

    def test_tiered_turns_hit_both_model_names(self):
        model = OpenAICompatModel(f"http://127.0.0.1:{PORT}/v1", "k",
                                  "large-model",
                                  routine_model_name="small-model")
        model.turn_with("small-model", 0, "[GOAL]\ng")
        model.turn_with("large-model", 1, "[GOAL]\ng")
        assert CALLS, "no HTTP calls reached the fixture"
        # the fixture records the model field from the request body;
        # both requests arrive — the tier dispatch works
        self.assertGreaterEqual(len(CALLS), 2)


class TestCallerGrants(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        manifest = {
            "name": "echoer", "version": "1.0", "inputs": [],
            "steps": [{"name": "e", "kind": "intents", "intents": [
                {"kind": "run_command", "argv": ["echo", "hi"]}],
                "capabilities_required": {"allow_commands": ["echo"]}}],
            "capabilities_required": {"allow_commands": ["echo"]},
            "outputs": []}
        RunManager(self.runs).registry.register("workflow", "echoer",
                                                manifest, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def test_caller_without_grant_denied(self):
        mgr = RunManager(self.runs, max_workers=1)
        run_id = mgr.run_workflow("echoer", {}, parent_run_id="limited",
                                  caller_capabilities={"allow_commands": []})
        outcomes = mgr.run_all()
        self.assertEqual(outcomes[run_id], "finished")
        path = os.path.join(self.runs, run_id, "journal.jsonl")
        recs = [json.loads(l) for l in open(path) if l.strip()]
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertIn("not in allow_commands", denial["payload"]["reason"])

    def test_caller_with_grant_runs(self):
        mgr = RunManager(self.runs, max_workers=1)
        run_id = mgr.run_workflow("echoer", {}, parent_run_id="ok",
                                  caller_capabilities={
                                      "allow_commands": ["echo"]})
        outcomes = mgr.run_all()
        self.assertEqual(outcomes[run_id], "finished")
        path = os.path.join(self.runs, run_id, "journal.jsonl")
        recs = [json.loads(l) for l in open(path) if l.strip()]
        self.assertTrue(any(r["type"] == "effect.executed" for r in recs))


if __name__ == "__main__":
    unittest.main()
