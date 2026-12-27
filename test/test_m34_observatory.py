"""M34: the observatory — one trace id threads spawn trees and
dispatched remote legs; the query reconstructs the tree with outcomes,
durations, and spend."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class TestTraceIdentity(unittest.TestCase):
    """M34-0: causal links carry the trace id."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_spawned_child_inherits_the_trace(self):
        self.mgr.submit(RunSpec(
            goal="spawn work", run_id="root-run",
            capabilities={"allow_spawn": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "spawn_run", "child_goal": "child work",
                "child_steps": [{"kind": "final",
                                 "answer": "child done"}],
                "child_capabilities": {"allow_commands": []}}},
                {"kind": "final", "answer": "root done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        child = [json.loads(l) for l in open(
            os.path.join(self.runs, "root-run.child-intent-1",
                         "journal.jsonl")) if l.strip()]
        started = next(r for r in child if r["type"] == "run.started")
        self.assertEqual(started["payload"]["trace_id"], "root-run")
        parent = [json.loads(l) for l in open(
            os.path.join(self.runs, "root-run", "journal.jsonl"))
            if l.strip()]
        spawned = next(r for r in parent if r["type"] == "run.spawned")
        self.assertEqual(spawned["payload"]["trace_id"], "root-run")
        self.assertEqual(spawned["payload"]["cause_run_id"], "root-run")

    def test_root_run_traces_to_itself(self):
        self.mgr.submit(RunSpec(goal="simple", run_id="solo",
                                capabilities={"allow_commands": []},
                                steps=[{"kind": "final",
                                        "answer": "done"}],
                                clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        recs = [json.loads(l) for l in open(
            os.path.join(self.runs, "solo", "journal.jsonl")) if l.strip()]
        self.assertEqual(
            next(r for r in recs
                 if r["type"] == "run.started")["payload"]["trace_id"],
            "solo")


class TestTraceFollow(unittest.TestCase):
    """M34-1: the causal tree, reconstructed from disk."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root_dir = os.path.join(self.tmp.name, "fleet")
        self.a = os.path.join(self.root_dir, "a")
        self.b = os.path.join(self.root_dir, "b")
        self.mgr_a = RunManager(self.a, max_workers=1)
        RunManager(self.b, max_workers=1)
        from fleet import Fleet
        self.fleet = Fleet(self.root_dir)
        self.manifest_b = self.fleet.register(self.b, name="beta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_spawn_tree_follows(self):
        self.mgr_a.submit(RunSpec(
            goal="spawn two", run_id="tree-root",
            capabilities={"allow_spawn": True},
            steps=[
                {"kind": "intent", "intent": {
                    "kind": "spawn_run", "child_goal": "leaf a",
                    "child_steps": [{"kind": "final",
                                     "answer": "leaf a done"}],
                    "child_capabilities": {"allow_commands": []}}},
                {"kind": "intent", "intent": {
                    "kind": "spawn_run", "child_goal": "leaf b",
                    "child_steps": [{"kind": "final",
                                     "answer": "leaf b done"}],
                    "child_capabilities": {"allow_commands": []}}},
                {"kind": "final", "answer": "root done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr_a.run_all()
        from trace import TraceQuery
        query = TraceQuery(self.a)
        tree = query.follow("tree-root")
        self.assertIsNotNone(tree)
        self.assertEqual(tree["root"], "tree-root")
        self.assertIn("tree-root.child-intent-1", tree["segments"])
        self.assertIn("tree-root.child-intent-2", tree["segments"])
        self.assertEqual(tree["totals"]["segments"], 3)
        # every segment carries attribution
        seg = tree["segments"]["tree-root.child-intent-1"]
        self.assertEqual(seg["outcome"], "finished")
        self.assertIsNotNone(seg["duration_s"])
        text = query.trace_text(tree)
        self.assertTrue(any("leaf a done" in line for line in text))

    def test_dispatch_leg_joins_the_trace(self):
        steps = [{"kind": "final", "answer": "remote work done"}]
        job_id = self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="remote leg",
            steps=steps, capability_ceiling={"allow_commands": []},
            job_id="trace-job-1")
        from fleet import PeerWorker
        PeerWorker(self.root_dir, self.b, name="beta").work_one()
        self.fleet.poll(self.a, job_id)
        from trace import TraceQuery
        query = TraceQuery(self.a)
        tree = query.follow("trace-job-1")
        self.assertEqual(len(tree["remote_legs"]), 1)
        leg = tree["remote_legs"][0]
        self.assertEqual(leg["node"], self.manifest_b["node_id"])
        self.assertEqual(leg["outcome"], "finished")
        # and the remote run's own journal carries the same trace id
        remote = [json.loads(l) for l in open(
            os.path.join(self.b, "dispatched-trace-job-1",
                         "journal.jsonl")) if l.strip()]
        self.assertEqual(
            next(r for r in remote
                 if r["type"] == "run.started")["payload"]["trace_id"],
            "trace-job-1")

    def test_follow_is_total_for_unknown_traces(self):
        from trace import TraceQuery
        query = TraceQuery(self.a)
        self.assertIsNone(query.follow(""))
        tree = query.follow("never-seen")
        self.assertEqual(tree["segments"], {})


class TestTraceAttribution(unittest.TestCase):
    """M34-3: latency and spend per segment."""

    def test_duration_and_tokens_per_segment(self):
        from trace import _segment_summary
        recs = [
            {"type": "sched.completed", "ts":
             "2026-09-26T00:00:00+00:00",
             "payload": {"run_id": "r", "outcome": "finished",
                         "tokens_in": 10, "tokens_out": 5}},
            {"type": "model.turn", "ts": "2026-09-26T00:00:01+00:00",
             "payload": {"usage": {"input_tokens": 100,
                                   "output_tokens": 50,
                                   "cost_usd": 0.02}}},
            {"type": "run.finished", "ts": "2026-09-26T00:00:02+00:00",
             "payload": {"answer": "done"}},
        ]
        seg = _segment_summary(recs)
        self.assertEqual(seg["duration_s"], 2.0)
        self.assertEqual(seg["tokens"]["in"], 110)
        self.assertEqual(seg["tokens"]["out"], 55)
        self.assertAlmostEqual(seg["cost_usd"], 0.02)


class TestTraceCLI(unittest.TestCase):
    """M34-2: harness trace."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        from test_m24_operator import run_cli
        run_cli("--json", "--root", self.root, "init")
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "traceable", "--run-id", "traced", "--stub")
        self.run_cli = run_cli

    def tearDown(self):
        self.tmp.cleanup()

    def test_trace_command(self):
        code, payload = self.run_cli("--json", "--root", self.root,
                                     "trace", "traced")
        self.assertEqual(code, 0)
        self.assertEqual(payload["root"], "traced")
        self.assertTrue(any("traced" in line
                            for line in payload["text"]))

    def test_unknown_trace_is_a_usage_error(self):
        code, payload = self.run_cli("--json", "--root", self.root,
                                     "trace", "ghost")
        self.assertEqual(code, 1)
        self.assertIn("no trace", payload["error"])


if __name__ == "__main__":
    unittest.main()
