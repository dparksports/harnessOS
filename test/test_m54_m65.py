"""M54-M65: the batch — idempotency, replay, tags, annotations, pause,
timeout, alerts, nesting, filters, evals, retirement."""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import Ledger, LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from test_m24_operator import run_cli  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.runs = os.path.join(self.root, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()


class TestIdempotency(Base):
    def test_double_submit_same_key_same_run(self):
        r1 = self.mgr.submit(RunSpec(goal="once", run_id="a1",
            capabilities={}, steps=[{"kind": "final", "answer": "d"}],
            clock=LogicalClock(BASE_MS), idempotency_key="k1"))
        r2 = self.mgr.submit(RunSpec(goal="once", run_id="a2",
            capabilities={}, steps=[{"kind": "final", "answer": "d"}],
            clock=LogicalClock(BASE_MS), idempotency_key="k1"))
        self.assertEqual(r1, r2)


class TestDeadLetterReplay(Base):
    def test_replay_clears_delivered(self):
        from webhooks import WebhookRegistry
        path = os.path.join(self.runs, "w.json")
        registry = WebhookRegistry(path)
        registry.dead_letters = [{"event_type": "run.finished",
                                  "url": "http://127.0.0.1:1/x",
                                  "payload": {}, "error": "old",
                                  "attempts": 3}]
        registry.save()
        result = registry.replay_dead_letters()
        self.assertEqual(result["delivered"], 0)
        self.assertEqual(result["still_dead"], 1)  # url unreachable


class TestTagsAndSearch(Base):
    def test_tag_then_search(self):
        self.registry = self.mgr.registry
        self.registry.register("dataset", "sales", {"rows": []}, "prep")
        self.registry.tag("sales", ["revenue", "2026"])
        self.assertEqual(self.registry.tags_for("sales"),
                         ["revenue", "2026"])
        hits = self.registry.search("revenue")
        self.assertEqual(hits[0]["name"], "sales")


class TestAnnotations(Base):
    def test_annotate_and_story(self):
        from story import render_story
        self.mgr.submit(RunSpec(goal="work", run_id="annotated",
            capabilities={}, steps=[{"kind": "final", "answer": "done"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        self.mgr.sysj.open()
        self.mgr.sysj.append("run.annotated", {
            "run_id": "annotated", "note": "reviewed by the board"})
        recs = list(self.mgr.sysj.records)
        lines = render_story(recs, "annotated")
        self.assertTrue(any("reviewed by the board" in l for l in lines))


class TestSchedulePause(Base):
    def test_paused_schedule_skips_firing(self):
        from schedules import ScheduleRunner
        runner = ScheduleRunner(self.runs, self.mgr)
        runner.create("* * * * *", "work", capabilities={},
                      steps=[{"kind": "final", "answer": "x"}],
                      schedule_id="pausable", created_ms=BASE_MS)
        runner.pause("pausable")
        self.assertEqual(runner.tick(BASE_MS + 120000), [])


class TestRunTimeout(Base):
    def test_wall_clock_timeout_finishes(self):
        import time as _t
        class SlowModel:
            model_name = "slow"
            def turn(self, index, context):
                _t.sleep(0.15)
                if index == 0:
                    return {"kind": "intent", "intent": {
                        "kind": "write_file", "path": "slow.txt",
                        "content": "x"}}
                return {"kind": "final", "answer": "never in time"}
        spec = RunSpec(goal="slow", run_id="timeout-run",
                       capabilities={"allow_commands": []},
                       model=SlowModel(), clock=LogicalClock(BASE_MS))
        spec.wall_clock_s = 0.05
        self.mgr.submit(spec)
        self.mgr.run_all()
        recs = [json.loads(l) for l in open(
            os.path.join(self.runs, "timeout-run", "journal.jsonl"))
            if l.strip()]
        self.assertIn("wall clock timeout",
                      recs[-1]["payload"]["answer"])


class TestBudgetAlerts(Base):
    def test_warn_at_80_percent(self):
        from spend import project_spend
        rows = os.path.join(self.runs, "burner")
        os.makedirs(rows, exist_ok=True)
        ledger = Ledger(os.path.join(rows, "journal.jsonl"),
                        clock=LogicalClock(BASE_MS))
        ledger.open()
        ledger.append("run.started", {"run_id": "burner", "goal": "g",
                                      "capabilities": {}})
        ledger.append("model.turn", {"run_id": "burner", "index": 0,
                                     "usage": {"input_tokens": 850,
                                               "output_tokens": 0,
                                               "cost_usd": 0.0}})
        ledger.close()
        self.mgr.registry.register("budget", "q", {"tokens": 1000},
                                   "operator")
        spec = RunSpec(goal="one more", run_id="alert-run",
                       capabilities={"allow_commands": [],
                                     "budget": "q"},
                       steps=[{"kind": "final", "answer": "x"}],
                       clock=LogicalClock(BASE_MS))
        self.mgr.submit(spec)
        warns = [r for r in self.mgr.sysj.records
                 if r["type"] == "budget.warn"]
        self.assertEqual(len(warns), 1)
        self.assertGreaterEqual(warns[0]["payload"]["ratio"], 0.8)


class TestNestedWorkflows(Base):
    def test_workflow_calls_workflow(self):
        child = {"name": "inner", "version": "1.0", "inputs": [],
                 "steps": [{"name": "inner-write", "kind": "intents",
                            "intents": [{"kind": "write_file",
                                         "path": "inner.txt",
                                         "content": "inner"}]}],
                 "capabilities_required": {}, "outputs": []}
        parent = {"name": "outer", "version": "1.0", "inputs": [],
                  "steps": [{"name": "call-inner", "kind": "workflow",
                             "workflow": "inner"}],
                  "capabilities_required": {}, "outputs": []}
        self.mgr.registry.register("workflow", "inner", child, "prep")
        self.mgr.registry.register("workflow", "outer", parent, "prep")
        run_id = self.mgr.run_workflow("outer", {}, parent_run_id="comp")
        self.mgr.run_all()
        recs = [json.loads(l) for l in open(
            os.path.join(self.runs, run_id, "journal.jsonl")) if l.strip()]
        paths = [r["payload"]["receipt"]["path"] for r in recs
                 if r["type"] == "effect.executed"]
        self.assertIn("inner.txt", paths)


class TestRunFilters(Base):
    def test_runs_status_filter(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "runs", "--status", "finished")
        self.assertEqual(code, 0)


class TestModelRetirement(Base):
    def test_retired_model_denied(self):
        from monitor import decide
        caps = {"_retired_models": {"old-model"},
                "model_access": {"old-model": "verified"}}
        result = decide({"kind": "model.infer", "model_name": "old-model",
                         "x": 0.5}, caps)
        self.assertEqual(result["decision"], "deny")
        self.assertIn("retired", result["reason"])


if __name__ == "__main__":
    unittest.main()
