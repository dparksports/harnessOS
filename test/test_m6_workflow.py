import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

MANIFEST = {
    "name": "greeting", "version": "1.0", "inputs": ["who"],
    "steps": [
        {"name": "write", "kind": "intents", "intents": [
            {"kind": "write_file", "path": "{{who}}.txt",
             "content": "hello"}]},
        {"name": "confirm", "kind": "intents", "intents": [
            {"kind": "run_command", "argv": ["echo", "done"]}]},
    ],
    "capabilities_required": {"allow_commands": ["echo"]},
    "outputs": ["{{who}}.txt"],
}


class TestWorkflowEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        RunManager(self.runs).registry.register("workflow", "greeting",
                                                MANIFEST, "run-1")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_workflow_runs_to_outputs(self):
        run_id = self.mgr.run_workflow("greeting", {"who": "alice"},
                                       parent_run_id="op")
        outcomes = self.mgr.run_all()
        self.assertEqual(outcomes[run_id], "finished")
        self.assertTrue(os.path.isfile(os.path.join(
            self.runs, run_id, "workspace", "alice.txt")))
        with open(os.path.join(self.runs, run_id, "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        wf_intents = [r["payload"]["intent_id"] for r in recs
                      if r["type"] == "intent.proposed"]
        self.assertTrue(any(i.startswith("wf-") for i in wf_intents))
        verify_chain(recs)

    def test_missing_param_rejected_at_submission(self):
        with self.assertRaises(ValueError):
            self.mgr.run_workflow("greeting", {}, parent_run_id="op")

    def test_undeclared_capability_denied_at_step(self):
        bad = {**MANIFEST, "name": "fetcher",
               "capabilities_required": {},
               "steps": [{"name": "fetch", "kind": "intents", "intents": [
                   {"kind": "fetch_url", "url": "http://127.0.0.1:1/x"}]}],
               "outputs": []}
        self.mgr.registry.register("workflow", "fetcher", bad, "run-1")
        # check_coverage inside run_workflow rejects before any run exists
        with self.assertRaises(ValueError):
            self.mgr.run_workflow("fetcher", {}, parent_run_id="op")
        self.assertFalse(os.path.exists(os.path.join(
            self.runs, "op.wf-fetcher", "journal.jsonl")))

    def test_missing_output_fails_the_run(self):
        bad = {**MANIFEST, "name": "nooutput", "inputs": [],
               "steps": [{"name": "confirm", "kind": "intents", "intents": [
                   {"kind": "run_command", "argv": ["echo", "hi"]}]}],
               "outputs": ["never-written.txt"]}
        self.mgr.registry.register("workflow", "nooutput", bad, "run-1")
        run_id = self.mgr.run_workflow("nooutput", {}, parent_run_id="op2")
        outcomes = self.mgr.run_all()
        self.assertEqual(outcomes[run_id], "failed")


if __name__ == "__main__":
    unittest.main()
