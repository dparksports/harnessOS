"""M26: the certified OS — durable trigger cursors, provider models on
the operator surface, journaled run specs, and chaos proofing for
provider-backed runs. No external network: providers are local fixtures."""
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
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def _body(content):
    return {"choices": [{"message": {"content": json.dumps(content)}}]}


class DeterministicProvider(BaseHTTPRequestHandler):
    """Returns the intent step while the run has no effects yet, and the
    final step afterwards — deterministic across process restarts,
    because it keys on the context the agent sends (which reflects the
    journal), not on call counts."""

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        context = self.rfile.read(length).decode("utf-8")
        messages = json.loads(context).get("messages", [])
        text = messages[-1]["content"] if messages else ""
        # deterministic across restarts: the context carries a [RESULTS]
        # section only after an effect has executed
        if "[RESULTS]" not in text:
            payload = _body({"kind": "intent", "intent": {
                "kind": "write_file", "path": "provider.txt",
                "content": "written live"}})
        else:
            payload = _body({"kind": "final",
                             "answer": "provider done"})
        payload["usage"] = {"prompt_tokens": 90, "completion_tokens": 24}
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ProviderFixture:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                         DeterministicProvider)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever,
                         daemon=True).start()

    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class TestDurableTriggerCursors(unittest.TestCase):
    """M26-0: records that arrive while the process is down fire on the
    next start — the scan position lives in the ledger."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_cursor_persists_and_catches_up(self):
        from triggers import TriggerRegistry
        trig1 = TriggerRegistry(self.runs, self.mgr)
        trig1.create("journal",
                     {"record_type": "sched.completed",
                      "payload": {"outcome": "finished"}},
                     {"goal": "react", "steps": [
                         {"kind": "final", "answer": "reacted"}]},
                     trigger_id="tj")
        # nothing has happened yet: first scan sets the cursor
        trig1.check_journal(self.mgr.sysj.records)
        self.assertGreaterEqual(trig1._last_journal_seq, -1)
        # the process dies; records arrive while it is down
        del trig1
        self.mgr.submit(RunSpec(goal="seed", run_id="seed",
                                capabilities={"allow_commands": []},
                                steps=[{"kind": "final", "answer": "x"}],
                                clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        # a fresh process boots, reads the persisted cursor, and fires
        trig2 = TriggerRegistry(self.runs, self.mgr)
        fired = trig2.check_journal(self.mgr.sysj.records)
        self.assertEqual(len(fired), 1)
        cursors = [r for r in trig2._records()
                   if r["type"] == "trigger.cursor"]
        self.assertTrue(cursors)
        self.mgr.run_all()
        run_id = fired[0]["run_id"]
        self.assertTrue(any(r["type"] == "run.finished"
                            for r in self._journal(run_id)))

    def _journal(self, run_id):
        jp = os.path.join(self.runs, run_id, "journal.jsonl")
        if not os.path.isfile(jp):
            return []
        return [json.loads(l) for l in open(jp) if l.strip()]


class TestProviderViaCLI(unittest.TestCase):
    """M26-1: the operator surface can drive the provider model."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        # flat import: test discovery puts the test/ directory itself on
        # sys.path (the dotted form collided with the stdlib `test`
        # package whenever the repo root was NOT on sys.path, which is
        # why these tests used to be excluded from CI)
        from test_m24_operator import run_cli
        self.run_cli = run_cli
        code, _ = run_cli("--json", "--root", self.root, "init")
        self.assertEqual(code, 0)
        self.fixture = ProviderFixture()

    def tearDown(self):
        self.fixture.stop()
        self.tmp.cleanup()

    def test_fixture_model_run_and_cost_in_journal(self):
        code, payload = self.run_cli(
            "--json", "--root", self.root, "run", "submit",
            "--goal", "write the file live", "--cap", "allow_commands=true",
            "--model", f"fixture:{self.fixture.url()}", "--run-id", "live-1")
        self.assertEqual(code, 0)
        self.assertEqual(payload["outcome"], "finished")
        jp = os.path.join(self.root, "runs", "live-1", "journal.jsonl")
        recs = [json.loads(l) for l in open(jp) if l.strip()]
        turn = next(r for r in recs if r["type"] == "model.turn")
        usage = turn["payload"]["usage"]
        self.assertGreater(usage["input_tokens"], 0)
        self.assertIn("cost_usd", usage)
        # the provider's intent was proposed, admitted, and executed
        self.assertTrue(any(
            r["type"] == "effect.executed"
            and r["payload"]["receipt"].get("path") == "provider.txt"
            for r in recs))

    def test_provider_without_env_is_a_clear_usage_error(self):
        old = {k: os.environ.pop(k, None) for k in ("HARNESSOS_BASE_URL",
                                                    "HARNESSOS_API_KEY")}
        self.addCleanup(lambda: [os.environ.__setitem__(k, v)
                                 if v is not None else os.environ.pop(k, None)
                                 for k, v in old.items()])
        code, payload = self.run_cli(
            "--json", "--root", self.root, "run", "submit",
            "--goal", "g", "--model", "provider")
        self.assertEqual(code, 1)
        self.assertIn("provider model unavailable", payload["error"])


class TestJournaledSpecs(unittest.TestCase):
    """M26-2: canned parked runs resume from the journal alone."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parked_run_resumes_without_caller_spec(self):
        spec = RunSpec(goal="wait then finish", run_id="self-healing",
                       capabilities={"allow_commands": []},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "run.wait", "event": "go"}},
                           {"kind": "final",
                            "answer": "resumed from the journal"}],
                       clock=LogicalClock(BASE_MS))
        mgr1 = RunManager(self.runs, max_workers=1)
        mgr1.submit(spec)
        self.assertEqual(mgr1.run_all()["self-healing"], "parked")
        del mgr1
        mgr2 = RunManager(self.runs, max_workers=1)
        # NO specs supplied — the journaled spec is enough
        mgr2.resume_event("go")
        outcomes = mgr2.run_all()
        self.assertEqual(outcomes["self-healing"], "finished")
        recs = [json.loads(l) for l in open(
            os.path.join(self.runs, "self-healing", "journal.jsonl"))
            if l.strip()]
        self.assertEqual(recs[-1]["payload"]["answer"],
                         "resumed from the journal")
        started = next(r for r in recs if r["type"] == "run.started")
        self.assertEqual(started["payload"]["spec"]["model_kind"],
                         "CannedModel")


class TestProviderChaos(unittest.TestCase):
    """M26-3: the chaos matrix over provider-backed runs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.fixture = ProviderFixture()
        self.addCleanup(self.fixture.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_crash_at_every_position_converges(self):
        from chaos import chaos_matrix, finished_answer
        from agent import Agent
        from model import OpenAICompatModel
        from effector import Effector

        def make_agent(run_id):
            run_dir = os.path.join(self.runs, run_id)
            os.makedirs(run_dir, exist_ok=True)
            model = OpenAICompatModel(base_url=self.fixture.url(),
                                      api_key="sk-fixture",
                                      model_name="fixture-model")
            return Agent(journal_path=os.path.join(run_dir,
                                                   "journal.jsonl"),
                         run_id=run_id, goal="provider chaos",
                         capabilities={"allow_commands": []},
                         model=model,
                         workspace=os.path.join(run_dir, "workspace"))

        ref = make_agent("chaos-ref")
        ref.run()
        ref_records = ref.journal.records
        ref_lines = open(ref.journal.path).read().splitlines()
        self.assertIsNotNone(finished_answer(ref_records))
        ref.journal.close()

        def resume_fn(k, seed_lines):
            run_dir = os.path.join(self.runs, f"chaos-k{k}")
            os.makedirs(run_dir, exist_ok=True)
            jp = os.path.join(run_dir, "journal.jsonl")
            with open(jp, "w") as f:
                f.write("\n".join(seed_lines) + "\n")
            agent = Agent(journal_path=jp, run_id="chaos-ref",
                          goal="provider chaos",
                          capabilities={"allow_commands": []},
                          model=OpenAICompatModel(
                              base_url=self.fixture.url(),
                              api_key="sk-fixture",
                              model_name="fixture-model"),
                          workspace=os.path.join(run_dir, "workspace"))
            agent.run()
            return agent.journal.records, None

        report = chaos_matrix(ref_records, ref_lines, resume_fn)
        self.assertEqual(report["diverged"], [],
                         f"diverged at positions {report['diverged']}")
        self.assertEqual(report["positions"], len(ref_lines))


if __name__ == "__main__":
    unittest.main()
