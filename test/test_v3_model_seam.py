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

from agent import Agent  # noqa: E402
from ledger import LogicalClock, verify_chain  # noqa: E402
from model import OpenAICompatModel, parse_model_response  # noqa: E402
from protocol import MODEL_TURN, RUN_FINISHED  # noqa: E402

FIXTURE_PORT = 8902
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

INTENT_WRITE = json.dumps({"kind": "intent", "intent": {
    "kind": "write_file", "path": "hello.txt", "content": "hi\n"}})
FINAL_DONE = json.dumps({"kind": "final", "answer": "done"})


class _CompletionsFixture(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        server = self.server
        if getattr(server, "endless", None) is not None:
            content = server.endless
        else:
            try:
                content = server.responses.pop(0)
            except IndexError:
                content = FINAL_DONE
        body = json.dumps({
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 42, "completion_tokens": 7},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def make_agent(root, model, **kwargs):
    return Agent(
        journal_path=os.path.join(root, "journal.jsonl"),
        run_id="seam-run", goal="g", capabilities={"allow_commands": ["echo"]},
        model=model, workspace=os.path.join(root, "workspace"),
        clock=LogicalClock(BASE_MS), **kwargs)


def load(root):
    with open(os.path.join(root, "journal.jsonl")) as f:
        return [json.loads(line) for line in f if line.strip()]


class TestModelSeam(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", FIXTURE_PORT),
                                          _CompletionsFixture)
        self.server.responses = []
        self.server.endless = None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _model(self):
        return OpenAICompatModel(f"http://127.0.0.1:{FIXTURE_PORT}/v1",
                                 "test-key-not-a-secret", "fixture-model")

    def test_full_run_against_fixture(self):
        self.server.responses = [INTENT_WRITE, FINAL_DONE]
        make_agent(self.tmp.name, self._model()).run()
        records = load(self.tmp.name)
        self.assertTrue(any(r["type"] == RUN_FINISHED for r in records))
        turns = [r for r in records if r["type"] == MODEL_TURN]
        # M22-0: cost_usd is journaled with provider-reported usage
        # (0.0 without a price sheet)
        self.assertEqual(turns[0]["payload"]["usage"],
                         {"input_tokens": 42, "output_tokens": 7,
                          "cost_usd": 0.0})
        verify_chain(records)

    def test_repair_retry_recovers_from_invalid_output(self):
        self.server.responses = ["this is not json at all", INTENT_WRITE,
                                 FINAL_DONE]
        make_agent(self.tmp.name, self._model()).run()
        records = load(self.tmp.name)
        self.assertTrue(any(r["type"] == RUN_FINISHED
                            and r["payload"]["answer"] == "done"
                            for r in records))

    def test_persistent_invalid_output_ends_run(self):
        self.server.responses = ["still not json", "also not json"]
        make_agent(self.tmp.name, self._model()).run()
        records = load(self.tmp.name)
        self.assertTrue(any(r["type"] == RUN_FINISHED
                            and r["payload"]["answer"] ==
                            "model produced invalid output" for r in records))

    def test_turn_budget_exhaustion(self):
        self.server.endless = INTENT_WRITE  # always proposes, never finishes
        make_agent(self.tmp.name, self._model(), max_turns=5).run()
        records = load(self.tmp.name)
        finished = next(r for r in records if r["type"] == RUN_FINISHED)
        self.assertEqual(finished["payload"]["answer"], "turn budget exhausted")
        self.assertEqual(len([r for r in records
                              if r["type"] == MODEL_TURN]), 5)

    def test_token_budget_exhaustion(self):
        self.server.endless = INTENT_WRITE
        make_agent(self.tmp.name, self._model(), max_total_tokens=60).run()
        records = load(self.tmp.name)
        finished = next(r for r in records if r["type"] == RUN_FINISHED)
        self.assertEqual(finished["payload"]["answer"], "budget exhausted")
        self.assertEqual(len([r for r in records
                              if r["type"] == MODEL_TURN]), 1)


class TestParseAndCli(unittest.TestCase):
    def test_parse_accepts_fenced_json(self):
        step = parse_model_response('```json\n{"kind": "final", "answer": "x"}\n```')
        self.assertEqual(step["answer"], "x")

    def test_parse_rejects_unknown_kind(self):
        with self.assertRaises(ValueError):
            parse_model_response('{"kind": "vibes"}')

    def test_run_py_real_without_env_exits_nonzero(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
        result = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "run.py"),
             "--model", "real"],
            cwd=REPO, env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HARNESSOS_MODEL", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
