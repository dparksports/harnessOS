import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from model import CannedModel  # noqa: E402
from protocol import (  # noqa: E402
    RUN_FINISHED, SCHED_COMPLETED, SCHED_DEQUEUED, SCHED_ENQUEUED,
)
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def echo_steps(answer="done"):
    return [
        {"kind": "intent", "intent": {
            "kind": "run_command", "argv": ["echo", "hi"]}},
        {"kind": "final", "answer": answer},
    ]


class TestRunManagerSequential(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def _spec(self, i):
        return RunSpec(goal=f"g{i}",
                       capabilities={"allow_commands": ["echo"]},
                       steps=echo_steps(), run_id=f"run-{i}",
                       clock=LogicalClock(BASE_MS + i * 1_000_000))

    def test_three_runs_and_system_journal_triples(self):
        mgr = RunManager(self.runs, max_workers=1)
        for i in range(3):
            mgr.submit(self._spec(i))
        outcomes = mgr.run_all()
        self.assertEqual(set(outcomes.values()), {"finished"})
        verify_chain(mgr.sysj.records)
        for i in range(3):
            kinds = [r["type"] for r in mgr.sysj.records
                     if r["payload"]["run_id"] == f"run-{i}"]
            self.assertEqual(kinds, ["sched.enqueued", "sched.dequeued",
                                     "sched.completed"])
            path = os.path.join(self.runs, f"run-{i}", "journal.jsonl")
            with open(path) as f:
                recs = [json.loads(line) for line in f if line.strip()]
            self.assertTrue(any(r["type"] == RUN_FINISHED for r in recs))

    def test_auto_assigned_run_ids(self):
        mgr = RunManager(self.runs, max_workers=1)
        rid = mgr.submit(RunSpec(goal="g", capabilities={},
                                 steps=[{"kind": "final", "answer": "x"}]))
        self.assertEqual(rid, "run-1")

    def test_tokens_totalled_in_sched_completed(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(self._spec(0))
        mgr.run_all()
        completed = next(r for r in mgr.sysj.records
                         if r["type"] == SCHED_COMPLETED)
        self.assertEqual(completed["payload"]["outcome"], "finished")
        self.assertGreater(completed["payload"]["tokens_in"], 0)


class TestConcurrency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def _sleep_spec(self, i, seconds="0.5"):
        return RunSpec(goal=f"sleep-{i}",
                       capabilities={"allow_commands": ["sleep"]},
                       steps=[
                           {"kind": "intent", "intent": {
                               "kind": "run_command",
                               "argv": ["sleep", seconds]}},
                           {"kind": "final", "answer": "slept"},
                       ],
                       run_id=f"sleep-{i}")

    def test_parallel_speedup(self):
        mgr = RunManager(self.runs, max_workers=1)
        for i in range(4):
            mgr.submit(self._sleep_spec(i))
        start = time.monotonic()
        outcomes = mgr.run_all(max_workers=2)
        elapsed = time.monotonic() - start
        self.assertEqual(set(outcomes.values()), {"finished"})
        # serial lower bound is 2.0s; two workers must beat 1.8s (generous)
        self.assertLess(elapsed, 1.8, f"no parallelism: {elapsed:.2f}s")

    def test_multiple_workers_used(self):
        mgr = RunManager(self.runs, max_workers=1)
        for i in range(6):
            mgr.submit(RunSpec(goal=f"g{i}", capabilities={},
                               steps=[{"kind": "final", "answer": "x"}],
                               run_id=f"quick-{i}"))
        mgr.run_all(max_workers=3)
        workers = {r["payload"]["worker"] for r in mgr.sysj.records
                   if r["type"] == SCHED_DEQUEUED}
        self.assertGreaterEqual(len(workers), 2)

    def test_failure_isolation(self):
        class ExplodingModel:
            def turn(self, index, context):
                raise RuntimeError("boom")

        mgr = RunManager(self.runs, max_workers=2)
        mgr.submit(RunSpec(goal="bad", capabilities={}, run_id="bad-run",
                           model=ExplodingModel()))
        mgr.submit(RunSpec(goal="good", capabilities={},
                           steps=[{"kind": "final", "answer": "ok"}],
                           run_id="good-run"))
        outcomes = mgr.run_all()
        self.assertEqual(outcomes["bad-run"], "failed")
        self.assertEqual(outcomes["good-run"], "finished")
        verify_chain(mgr.sysj.records)


class TestBudgets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def _writer_spec(budget=None):
        steps = [{"kind": "intent", "intent": {
            "kind": "write_file", "path": f"f{i}.txt", "content": "x" * 50}}
            for i in range(3)]
        steps.append({"kind": "final", "answer": "all written"})
        return RunSpec(goal="write three files",
                       capabilities={"allow_commands": []}, steps=steps,
                       run_id="budgeted", max_total_tokens=budget,
                       clock=LogicalClock(BASE_MS))

    @staticmethod
    def _load(run_id, runs):
        with open(os.path.join(runs, run_id, "journal.jsonl")) as f:
            return [json.loads(line) for line in f if line.strip()]

    def test_budget_cuts_run_mid_script(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(self._writer_spec(budget=150))
        outcomes = mgr.run_all()
        self.assertEqual(outcomes["budgeted"], "budget_exhausted")
        records = self._load("budgeted", self.runs)
        finished = next(r for r in records if r["type"] == RUN_FINISHED)
        self.assertEqual(finished["payload"]["answer"], "budget exhausted")
        turns = [r for r in records
                 if r["type"] == "model.turn"]
        self.assertLess(len(turns), 4)  # cut before the script completed
        # Pre-turn gate on the projected total: the journaled cumulative was
        # within budget before the last turn; it may overshoot by that one
        # turn's actual usage (output is unknown until the turn completes).
        last = turns[-1]["payload"]["usage"]
        total_before_last = sum(
            t["payload"]["usage"]["input_tokens"]
            + t["payload"]["usage"]["output_tokens"] for t in turns[:-1])
        self.assertLessEqual(total_before_last, 150)
        self.assertGreater(last["input_tokens"] + last["output_tokens"], 0)

    def test_generous_budget_completes(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(self._writer_spec(budget=100000))
        outcomes = mgr.run_all()
        self.assertEqual(outcomes["budgeted"], "finished")
        records = self._load("budgeted", self.runs)
        self.assertEqual(len([r for r in records
                              if r["type"] == "model.turn"]), 4)

    def test_sched_completed_totals_match_journal(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(self._writer_spec())
        mgr.run_all()
        completed = next(r for r in mgr.sysj.records
                         if r["type"] == SCHED_COMPLETED)
        records = self._load("budgeted", self.runs)
        journal_in = sum(r["payload"]["usage"]["input_tokens"]
                         for r in records if r["type"] == "model.turn")
        journal_out = sum(r["payload"]["usage"]["output_tokens"]
                          for r in records if r["type"] == "model.turn")
        self.assertEqual(completed["payload"]["tokens_in"], journal_in)
        self.assertEqual(completed["payload"]["tokens_out"], journal_out)


if __name__ == "__main__":
    unittest.main()
