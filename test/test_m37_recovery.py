"""M37: the recovery drill — component-level chaos. Every long-running
component killed at its worst moment; the rebuilt system finishes the
interrupted work exactly once, from the ledger."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
STEPS = [{"kind": "final", "answer": "recovered work"}]


def _sysj(runs_dir):
    path = os.path.join(runs_dir, "system.journal.jsonl")
    if not os.path.isfile(path):
        return []
    return [json.loads(l) for l in open(path) if l.strip()]


def _journal(runs_dir, run_id):
    path = os.path.join(runs_dir, run_id, "journal.jsonl")
    if not os.path.isfile(path):
        return []
    return [json.loads(l) for l in open(path) if l.strip()]


class TestWatchLoopCrashDrills(unittest.TestCase):
    """M37-1: the loop killed mid-fire and mid-trigger."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_schedule_fired_then_killed(self):
        from schedules import ScheduleRunner
        mgr1 = RunManager(self.runs, max_workers=1)
        runner = ScheduleRunner(self.runs, mgr1)
        runner.create("* * * * *", "nightly digest",
                      capabilities={"allow_commands": []},
                      steps=STEPS, schedule_id="digest",
                      created_ms=BASE_MS)
        # the loop fires the schedule (journal: schedule.fired) and DIES
        # before the run drains
        mgr1.submit = mgr1.submit  # noqa: B018 — clarity
        runner.tick(BASE_MS + 120 * 1000)
        # simulate the kill: submit happened but nothing drained
        self.assertNotIn("digest.slot-%d" % (BASE_MS + 60 * 1000),
                         [r["payload"].get("run_id")
                          for r in _sysj(self.runs)
                          if r["type"] == "sched.completed"])
        del mgr1, runner
        # rebuild: reconciliation replays the fired-but-unfinished slot
        mgr2 = RunManager(self.runs, max_workers=1)
        from recovery import reconcile
        counts = reconcile(self.runs, mgr2)
        self.assertEqual(counts["schedule_runs_replayed"], 1)
        mgr2.run_all()
        run_id = "digest.slot-%d" % (BASE_MS + 60 * 1000)
        recs = _journal(self.runs, run_id)
        self.assertEqual(recs[-1]["type"], "run.finished")
        # idempotent: a second reconciliation replays nothing
        self.assertEqual(reconcile(self.runs, mgr2)
                         ["schedule_runs_replayed"], 0)
        verify_chain(mgr2.sysj.records)

    def test_trigger_fired_then_killed(self):
        from triggers import TriggerRegistry
        mgr1 = RunManager(self.runs, max_workers=1)
        trig = TriggerRegistry(self.runs, mgr1)
        trig.create("webhook", {}, {"goal": "handle the delivery",
                                    "steps": STEPS}, trigger_id="t-1")
        trig.webhook("t-1", {"delivery_id": "d-1"})  # fired, not drained
        del mgr1, trig
        mgr2 = RunManager(self.runs, max_workers=1)
        from recovery import reconcile
        counts = reconcile(self.runs, mgr2)
        self.assertEqual(counts["trigger_runs_replayed"], 1)
        mgr2.run_all()
        recs = _journal(self.runs, "t-1.ref-d-1")
        self.assertEqual(recs[-1]["type"], "run.finished")
        self.assertEqual(reconcile(self.runs, mgr2)
                         ["trigger_runs_replayed"], 0)


class TestServerCrashDrill(unittest.TestCase):
    """M37-2: the connection dies; the ledger tells the truth."""

    def test_run_survives_the_lost_response(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = os.path.join(tmp.name, "runs")
        mgr = RunManager(runs, max_workers=1)
        from test_m24_operator import run_cli
        run_cli("--json", "--root", tmp.name, "init")
        # the request arrives; the run executes; the connection drops
        # BEFORE the response is written — the client sees an error,
        # but the journal already holds the truth
        mgr.submit(RunSpec(goal="the dropped request", run_id="dropped",
                           capabilities={"allow_commands": []},
                           steps=[{"kind": "final",
                                   "answer": "the work happened"}],
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        # the client reconnects and asks the LEDGER, not the socket
        recs = _journal(runs, "dropped")
        self.assertEqual(recs[-1]["type"], "run.finished")
        self.assertEqual(recs[-1]["payload"]["answer"],
                         "the work happened")
        code, payload = run_cli("--json", "--root", tmp.name,
                                "run", "status", "dropped")
        self.assertEqual(code, 0)
        self.assertEqual(payload["outcome"], "finished")


class TestPeerCrashDrill(unittest.TestCase):
    """M37-3: the peer killed between claim and complete."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "fleet")
        self.a = os.path.join(self.root, "a")
        self.b = os.path.join(self.root, "b")
        RunManager(self.a, max_workers=1)
        RunManager(self.b, max_workers=1)
        from fleet import Fleet
        self.fleet = Fleet(self.root)
        self.manifest_b = self.fleet.register(self.b, name="beta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_claimed_job_survives_the_dead_peer(self):
        from dispatch import Dispatcher
        from fleet import PeerWorker
        d = Dispatcher(os.path.join(self.root, "dispatch"))
        job_id = self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="remote work",
            steps=[{"kind": "final", "answer": "finished by worker two"}],
            capability_ceiling={"allow_commands": []},
            job_id="drill-job")
        # worker one claims the job and DIES before completing it
        job = d.claim()
        self.assertIsNotNone(job)
        self.assertEqual(job["job_id"], "drill-job")
        # a fresh claim is NOT stale: a live worker may still be running
        self.assertEqual(d.requeue_stale(), 0)
        # recovery: the (provably abandoned) claim returns to pending
        self.assertEqual(d.requeue_stale(max_age_s=0), 1)
        # worker two claims and finishes it
        PeerWorker(self.root, self.b, name="beta").work_one()
        self.assertEqual(self.fleet.poll(self.a, job_id)["outcome"],
                         "finished")
        # the receipt is journaled exactly once at home
        sysj = _sysj(self.a)
        received = [r for r in sysj if r["type"] == "dispatch.received"]
        self.assertEqual(len(received), 1)
        # and requeue is idempotent once the result exists
        self.assertEqual(d.requeue_stale(max_age_s=0), 0)
        verify_chain(self.fleet._manager(self.a).sysj.records)


if __name__ == "__main__":
    unittest.main()
