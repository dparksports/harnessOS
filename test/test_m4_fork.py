import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from protocol import RUN_FORKED, RUN_FINISHED  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

WRITER_STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": f"f{i}.txt", "content": "x" * 40}}
    for i in range(3)]
WRITER_STEPS.append({"kind": "final", "answer": "all written"})


def exhausted_writer_run(mgr, run_id, budget):
    mgr.submit(RunSpec(goal="write three files",
                       capabilities={"allow_commands": []},
                       steps=WRITER_STEPS, run_id=run_id,
                       max_total_tokens=budget,
                       clock=LogicalClock(BASE_MS)))
    return mgr.run_all()


class TestFork(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fork_completes_what_budget_killed(self):
        mgr = RunManager(self.runs, max_workers=1)
        outcomes = exhausted_writer_run(mgr, "source", 150)
        self.assertEqual(outcomes["source"], "budget_exhausted")
        source_path = os.path.join(self.runs, "source", "journal.jsonl")
        parent_before = open(source_path, "rb").read()
        # fork from the last durable effect of the prefix
        recs = [json.loads(line) for line in open(source_path) if line.strip()]
        from_seq = max(r["seq"] for r in recs
                       if r["type"] == "effect.executed")

        child = mgr.fork("source", from_seq, max_total_tokens=100000,
                         steps=WRITER_STEPS)  # fresh continuation script
        outcomes_after = mgr.run_all()
        assert outcomes_after.get(child) == "finished"

        # parent untouched
        self.assertEqual(open(source_path, "rb").read(), parent_before)
        # child journal: self-consistent, honestly labeled, complete
        child_path = os.path.join(self.runs, child, "journal.jsonl")
        with open(child_path) as f:
            child_recs = [json.loads(line) for line in f if line.strip()]
        verify_chain(child_recs)
        forked = next(r for r in child_recs if r["type"] == RUN_FORKED)
        self.assertEqual(forked["payload"]["source_run_id"], "source")
        self.assertEqual(forked["payload"]["from_seq"], from_seq)
        finished = next(r for r in child_recs if r["type"] == RUN_FINISHED)
        self.assertEqual(finished["payload"]["answer"], "all written")
        for i in range(3):
            self.assertTrue(os.path.isfile(os.path.join(
                self.runs, child, "workspace", f"f{i}.txt")))

    def test_fork_via_agent_intent(self):
        mgr = RunManager(self.runs, max_workers=1)
        exhausted_writer_run(mgr, "src2", 150)
        recs = [json.loads(line) for line in
                open(os.path.join(self.runs, "src2", "journal.jsonl"))
                if line.strip()]
        from_seq = max(r["seq"] for r in recs
                       if r["type"] == "effect.executed")
        mgr.submit(RunSpec(
            goal="fork it", run_id="forker",
            capabilities={"allow_fork": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "run.fork", "source_run_id": "src2",
                "from_seq": from_seq}},
                {"kind": "final", "answer": "forked"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        receipt = next(r for r in
                       [json.loads(line) for line in
                        open(os.path.join(self.runs, "forker",
                                          "journal.jsonl")) if line.strip()]
                       if r["type"] == "effect.executed")["payload"]["receipt"]
        self.assertIn("child_run_id", receipt)
        with open(os.path.join(self.runs, receipt["child_run_id"],
                               "journal.jsonl")) as f:
            verify_chain([json.loads(line) for line in f if line.strip()])

    def test_fork_out_of_range_is_error_receipt(self):
        mgr = RunManager(self.runs, max_workers=1)
        exhausted_writer_run(mgr, "src3", 150)
        mgr.submit(RunSpec(
            goal="bad fork", run_id="badforker",
            capabilities={"allow_fork": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "run.fork", "source_run_id": "src3",
                "from_seq": 999}},
                {"kind": "final", "answer": "e"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        receipt = next(r for r in
                       [json.loads(line) for line in
                        open(os.path.join(self.runs, "badforker",
                                          "journal.jsonl")) if line.strip()]
                       if r["type"] == "effect.executed")["payload"]["receipt"]
        self.assertIn("error", receipt)

    def test_fork_without_grant_denied(self):
        mgr = RunManager(self.runs, max_workers=1)
        exhausted_writer_run(mgr, "src4", 150)
        mgr.submit(RunSpec(
            goal="no grant", run_id="nofork",
            capabilities={},
            steps=[{"kind": "intent", "intent": {
                "kind": "run.fork", "source_run_id": "src4",
                "from_seq": 2}},
                {"kind": "final", "answer": "e"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        recs = [json.loads(line) for line in
                open(os.path.join(self.runs, "nofork", "journal.jsonl"))
                if line.strip()]
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertEqual(denial["payload"]["reason"], "fork not granted")

    def test_forked_usage_inherits_prefix(self):
        mgr = RunManager(self.runs, max_workers=1)
        exhausted_writer_run(mgr, "src5", 150)
        recs = [json.loads(line) for line in
                open(os.path.join(self.runs, "src5", "journal.jsonl"))
                if line.strip()]
        from_seq = max(r["seq"] for r in recs
                       if r["type"] == "effect.executed")
        prefix_tokens = sum(
            r["payload"]["usage"]["input_tokens"]
            + r["payload"]["usage"]["output_tokens"]
            for r in recs[:from_seq + 1] if r["type"] == "model.turn")
        child = mgr.fork("src5", from_seq, max_total_tokens=100000)
        mgr.run_all()
        completed = next(r for r in mgr.sysj.records
                         if r["type"] == "sched.completed"
                         and r["payload"]["run_id"] == child)
        # prefix usage is inherited, not double-charged: the child's total
        # (in+out) is at least the prefix usage but far less than a full rerun
        # of all four turns would cost
        child_total = (completed["payload"]["tokens_in"]
                       + completed["payload"]["tokens_out"])
        self.assertGreaterEqual(child_total, prefix_tokens)
        self.assertLess(child_total, prefix_tokens * 3)


if __name__ == "__main__":
    unittest.main()
