"""M21: the debt retirement — regression tests for every dispositioned
audit item. Each test names the audit item it closes."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from server import serve  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8941

ECHO_MANIFEST = {
    "name": "echoer", "version": "1.0", "inputs": [],
    "steps": [{"name": "e", "kind": "intents", "intents": [
        {"kind": "run_command", "argv": ["echo", "hi"]}], "outputs": []}],
    "capabilities_required": {"allow_commands": ["echo"]},
    "outputs": []}


def _post(params, port=PORT):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/run",
        data=json.dumps({"params": params}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def _run_journal(runs_dir, run_id):
    path = os.path.join(runs_dir, run_id, "journal.jsonl")
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


class TestServerGrantPostures(unittest.TestCase):
    """O1: the HTTP boundary proves all three grant postures — named
    grants run, empty grants deny, unset grants are operator trust."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        RunManager(self.runs).registry.register("workflow", "echoer",
                                                ECHO_MANIFEST, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def _serve(self, grants):
        httpd = serve("echoer", self.runs, PORT, grants=grants)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        return httpd

    def test_named_grants_run(self):
        self._serve({"allow_commands": ["echo"]})
        payload = _post({})
        self.assertEqual(payload["outcome"], "finished")
        recs = _run_journal(self.runs, payload["run_id"])
        self.assertTrue(any(r["type"] == "effect.executed" for r in recs))

    def test_empty_grants_deny_on_the_record(self):
        self._serve({})
        payload = _post({})
        self.assertEqual(payload["outcome"], "finished")
        recs = _run_journal(self.runs, payload["run_id"])
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertIn("not in allow_commands", denial["payload"]["reason"])
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))

    def test_narrowed_grants_intersect(self):
        # grants narrower than the manifest: intersection is empty
        self._serve({"allow_commands": []})
        payload = _post({})
        recs = _run_journal(self.runs, payload["run_id"])
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertIn("not in allow_commands", denial["payload"]["reason"])

    def test_unset_grants_are_operator_trust(self):
        # documented posture: serve(grants=None) runs with the manifest's
        # declared capabilities
        self._serve(None)
        payload = _post({})
        self.assertEqual(payload["outcome"], "finished")
        recs = _run_journal(self.runs, payload["run_id"])
        self.assertTrue(any(r["type"] == "effect.executed" for r in recs))


class TestWorkflowIdUniqueness(unittest.TestCase):
    """O3: identical (parent, workflow, params) submissions cannot share
    a journal — the first id is deterministic, collisions get a suffix."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        RunManager(self.runs).registry.register("workflow", "echoer",
                                                ECHO_MANIFEST, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def test_second_identical_submission_gets_unique_id(self):
        mgr = RunManager(self.runs, max_workers=1)
        first = mgr.run_workflow("echoer", {}, parent_run_id="dup")
        mgr.run_all()
        second = mgr.run_workflow("echoer", {}, parent_run_id="dup")
        mgr.run_all()
        self.assertNotEqual(first, second)
        self.assertTrue(os.path.exists(
            os.path.join(self.runs, first, "journal.jsonl")))
        self.assertTrue(os.path.exists(
            os.path.join(self.runs, second, "journal.jsonl")))
        # each journal holds exactly one run
        for rid in (first, second):
            recs = _run_journal(self.runs, rid)
            self.assertEqual(
                len([r for r in recs if r["type"] == "run.started"]), 1)

    def test_concurrent_submissions_get_unique_ids(self):
        mgr = RunManager(self.runs, max_workers=1)
        ids = []
        errors = []
        threads = []
        for _ in range(4):
            def go():
                try:
                    ids.append(mgr.run_workflow("echoer", {},
                                                parent_run_id="par"))
                except Exception as e:  # noqa: BLE001
                    errors.append(repr(e))
            t = threading.Thread(target=go)
            threads.append(t)
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(set(ids)), 4)


class TestRegistryCrossInstance(unittest.TestCase):
    """O10: a registry read racing a concurrent cross-instance write must
    tolerate a torn final line instead of crashing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_torn_final_line_is_tolerated(self):
        from registry import Registry
        reg = Registry(self.runs)
        reg.register("dataset", "ds-good", {"rows": []}, "prep")
        journal = os.path.join(self.runs, "registry.journal.jsonl")
        with open(journal, "a") as f:
            f.write('{"v": 1, "seq": 9, "type": "registry.published", '
                    '"payload": {"artif')  # torn: no newline, no close
        self.assertEqual(len(reg.by_name("ds-good")["content"]["rows"]), 0)
        self.assertEqual(len(reg.all("dataset")), 1)

    def test_mid_file_corruption_still_raises(self):
        from registry import Registry
        reg = Registry(self.runs)
        reg.register("dataset", "ds-a", {"rows": []}, "prep")
        reg.register("dataset", "ds-b", {"rows": []}, "prep")
        journal = os.path.join(self.runs, "registry.journal.jsonl")
        with open(journal) as f:
            lines = f.readlines()
        lines[0] = lines[0][:20] + "\n"  # corrupt the first (durable) line
        with open(journal, "w") as f:
            f.writelines(lines)
        with self.assertRaises(json.JSONDecodeError):
            reg.all("dataset")

    def test_write_read_stress_cross_instance(self):
        from registry import Registry
        writer = Registry(self.runs)
        reader = Registry(self.runs)
        errors = []

        def produce():
            for i in range(60):
                try:
                    writer.register("dataset", f"stress-{i}",
                                    {"rows": [{"x": [float(i)]}]}, "prep")
                except Exception as e:  # noqa: BLE001
                    errors.append(f"write {i}: {e}")

        def consume():
            for _ in range(200):
                try:
                    reader.all("dataset")
                except Exception as e:  # noqa: BLE001
                    errors.append(f"read: {e}")

        threads = [threading.Thread(target=produce),
                   threading.Thread(target=consume),
                   threading.Thread(target=consume)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(reader.all("dataset")), 60)


class TestRedeliveryVisibility(unittest.TestCase):
    """O4: run.resumed names exactly what the resume re-processes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_resume_names_redelivered_effect(self):
        from agent import Agent
        from ledger import Ledger
        from protocol import (RUN_STARTED, MODEL_TURN, INTENT_PROPOSED,
                              INTENT_ADMITTED)
        from model import CannedModel
        run_dir = os.path.join(self.runs, "crashy")
        os.makedirs(run_dir)
        journal_path = os.path.join(run_dir, "journal.jsonl")
        intent = {"kind": "write_file", "path": "out.txt", "content": "x"}
        ledger = Ledger(journal_path, clock=LogicalClock(BASE_MS))
        ledger.open()
        ledger.append(RUN_STARTED, {"run_id": "crashy", "goal": "g",
                                    "capabilities": {}})
        ledger.append(MODEL_TURN, {"run_id": "crashy", "index": 0,
                                   "response": {"kind": "intent",
                                                "intent": intent},
                                   "context": "c",
                                   "usage": {"input_tokens": 1,
                                             "output_tokens": 1}})
        ledger.append(INTENT_PROPOSED, {"run_id": "crashy",
                                        "intent_id": "intent-1",
                                        "intent": intent})
        ledger.append(INTENT_ADMITTED, {"run_id": "crashy",
                                        "intent_id": "intent-1"})
        ledger.close()
        agent = Agent(journal_path=journal_path, run_id="crashy", goal="g",
                      capabilities={},
                      model=CannedModel([{"kind": "final",
                                          "answer": "done"}]),
                      workspace=os.path.join(run_dir, "workspace"))
        agent.run()
        recs = _run_journal(self.runs, "crashy")
        resumed = next(r for r in recs if r["type"] == "run.resumed")
        self.assertEqual(resumed["payload"]["redelivers"],
                         ["effect:intent-1"])
        # the redelivered effect actually executed
        self.assertTrue(any(
            r["type"] == "effect.executed"
            and r["payload"]["intent_id"] == "intent-1" for r in recs))


class TestEvalDatasetPinning(unittest.TestCase):
    """O6: eval reports and gate facts carry the content hash of every
    dataset they measured."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        mgr = RunManager(self.runs, max_workers=1)
        rows = {"rows": [{"x": [i / 50.0], "y": 2 * (i / 50.0) + 1}
                         for i in range(50)]}
        mgr.registry.register("dataset", "ds-pin", rows, "prep")
        mgr.registry.register("eval_suite", "suite-pin",
                              {"checks": [{"dataset_name": "ds-pin",
                                           "max_error": 0.25}]}, "prep")
        mgr.submit(RunSpec(
            goal="train", run_id="pinner",
            capabilities={"allow_train": True, "allow_datasets": ["ds-pin"],
                          "max_train_params": 10},
            steps=[{"kind": "intent", "intent": {
                "kind": "train.start",
                "spec": {"input_dim": 1,
                         "layers": [{"kind": "linear", "units": 1}],
                         "seed": 7},
                "dataset_name": "ds-pin", "model_name": "pinned-model",
                "epochs": 100, "lr": 0.2}},
                {"kind": "final", "answer": "trained"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        mgr.submit(RunSpec(
            goal="eval", run_id="pin-evaluator",
            capabilities={"allow_eval": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": "pinned-model",
                "suite_name": "suite-pin"}},
                {"kind": "final", "answer": "evaluated"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        self.registry = mgr.registry
        self.expected_rows = rows

    def tearDown(self):
        self.tmp.cleanup()

    def test_gate_fact_pins_dataset_hashes(self):
        import hashlib
        from protocol import canonicalize
        expected = "sha256:" + hashlib.sha256(
            canonicalize(self.expected_rows)).hexdigest()
        fact = self.registry.by_name(
            "fact:model-gate:pinned-model:suite-pin")
        self.assertIsNotNone(fact)
        self.assertEqual(fact["content"]["dataset_sha256s"]["ds-pin"],
                         expected)
        report = self.registry.by_name(
            "pinned-model.suite-pin.report")
        self.assertEqual(report["content"]["dataset_sha256s"]["ds-pin"],
                         expected)


class TestManifestBudgetCoverage(unittest.TestCase):
    """O7: check_coverage dry-runs train intents through the monitor, so
    an over-budget training manifest is rejected before any run exists."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_over_budget_train_manifest_rejected_at_coverage(self):
        from manifest import check_coverage
        manifest = {
            "name": "trainer-wf", "version": "1.0", "inputs": [],
            "steps": [{"name": "t", "kind": "intents", "intents": [
                {"kind": "train.start",
                 "spec": {"input_dim": 1,
                          "layers": [{"kind": "linear", "units": 4}],
                          "seed": 7},
                 "dataset_name": "ds", "model_name": "m", "epochs": 5}],
                "outputs": []}],
            "capabilities_required": {
                "allow_train": True, "allow_datasets": ["ds"],
                "max_train_params": 1},
            "outputs": []}
        with self.assertRaises(ValueError) as ctx:
            check_coverage(manifest)
        self.assertIn("over budget", str(ctx.exception))


class TestAssertStableDecision(unittest.TestCase):
    """O8 decision: assert_stable stays a public diagnostic (NOT on the
    hot path — the resume path legitimately appends records, so a
    production assert would false-positive by design). Covered here so
    the guard itself is proven to work."""

    def test_detects_context_mutation(self):
        from context import assert_stable
        a = "[GOAL]\ndo the thing\n\n[FACTS]\n- x is true"
        b = "[GOAL]\ndo the thing\n\n[FACTS]\n- x is true"
        assert_stable(a, b)  # identical: no raise
        with self.assertRaises(ValueError):
            assert_stable(a, b + "\n- injected claim")


if __name__ == "__main__":
    unittest.main()
