import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from protocol import (  # noqa: E402
    INTENT_DENIED, RUN_SPAWNED, SCHED_ENQUEUED,
)
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def spawn_step(child_name, child_caps=None, **extra):
    return {"kind": "intent", "intent": {
        "kind": "spawn_run",
        "child_goal": f"write {child_name}",
        "child_steps": [
            {"kind": "intent", "intent": {
                "kind": "write_file", "path": child_name, "content": "x"}},
            {"kind": "final", "answer": f"{child_name} written"},
        ],
        "child_capabilities": child_caps if child_caps is not None else {},
        **extra,
    }}


class TestSpawn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parent_spawns_two_children(self):
        mgr = RunManager(self.runs, max_workers=2)
        mgr.submit(RunSpec(
            goal="fan out", run_id="parent",
            capabilities={"allow_spawn": True, "allow_commands": ["echo"]},
            steps=[spawn_step("a.txt"), spawn_step("b.txt"),
                   {"kind": "final", "answer": "fanned out"}],
            clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()

        self.assertEqual(outcomes["parent"], "finished")
        self.assertEqual(outcomes["parent.child-intent-1"], "finished")
        self.assertEqual(outcomes["parent.child-intent-2"], "finished")

        with open(os.path.join(self.runs, "parent", "journal.jsonl")) as f:
            parent = [json.loads(l) for l in f if l.strip()]
        spawned = [r for r in parent if r["type"] == RUN_SPAWNED]
        self.assertEqual(len(spawned), 2)

        for child in ("parent.child-intent-1", "parent.child-intent-2"):
            path = os.path.join(self.runs, child, "journal.jsonl")
            with open(path) as f:
                recs = [json.loads(l) for l in f if l.strip()]
            self.assertTrue(any(r["type"] == "run.finished" for r in recs))
        self.assertTrue(os.path.isfile(os.path.join(
            self.runs, "parent.child-intent-1", "workspace", "a.txt")))

        enqueued = [r for r in mgr.sysj.records if r["type"] == SCHED_ENQUEUED]
        for r in enqueued:
            if r["payload"]["run_id"].startswith("parent.child"):
                self.assertEqual(r["payload"]["parent_run_id"], "parent")
        verify_chain(mgr.sysj.records)

    def test_capability_escalation_denied(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(
            goal="try to escalate", run_id="esc",
            capabilities={"allow_spawn": True},  # parent has NO allow_commands
            steps=[spawn_step("x.txt", child_caps={"allow_commands": ["curl"]}),
                   {"kind": "final", "answer": "continued anyway"}],
            clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()

        self.assertEqual(outcomes["esc"], "finished")
        with open(os.path.join(self.runs, "esc", "journal.jsonl")) as f:
            recs = [json.loads(l) for l in f if l.strip()]
        denial = next(r for r in recs if r["type"] == INTENT_DENIED)
        self.assertEqual(denial["payload"]["reason"],
                         "capability escalation denied")
        self.assertFalse(os.path.exists(
            os.path.join(self.runs, "esc.child-intent-1", "journal.jsonl")))

    def test_children_never_get_allow_spawn(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit_child("p", "intent-1", "child goal",
                         [{"kind": "final", "answer": "x"}],
                         {"allow_spawn": True, "allow_commands": ["echo"]})
        queued = mgr._queue[0]
        self.assertNotIn("allow_spawn", queued.capabilities)

        # and the monitor would deny it even if it leaked through
        from monitor import decide
        result = decide({"kind": "spawn_run", "child_goal": "g",
                         "child_capabilities": {"allow_spawn": True}},
                        {"allow_spawn": True})
        self.assertEqual(result["decision"], "deny")
        self.assertEqual(result["reason"], "capability escalation denied")


if __name__ == "__main__":
    unittest.main()
