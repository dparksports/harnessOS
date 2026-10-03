"""M23: the always-on OS — schedules, triggers, durable waiting,
unattended guards, and the watch loop."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
# 2026-09-26 is a Saturday. 10:30 UTC.
STEPS = [{"kind": "final", "answer": "scheduled work done"}]


def read_journal(runs_dir, run_id):
    jp = os.path.join(runs_dir, run_id, "journal.jsonl")
    if not os.path.isfile(jp):
        return []
    with open(jp) as f:
        return [json.loads(line) for line in f if line.strip()]


class TestCronSubset(unittest.TestCase):
    def test_next_fire_basic(self):
        from schedules import next_fire
        # every hour on the half hour: after 10:31 -> 11:30
        after = int(datetime(2026, 9, 26, 10, 31,
                             tzinfo=timezone.utc).timestamp() * 1000)
        got = next_fire("30 * * * *", after)
        want = int(datetime(2026, 9, 26, 11, 30,
                            tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(got, want)

    def test_next_fire_step_and_dow(self):
        from schedules import next_fire
        # every 15 minutes: 10:00 -> 10:15
        after = int(datetime(2026, 9, 26, 10, 0,
                             tzinfo=timezone.utc).timestamp() * 1000)
        got = next_fire("*/15 * * * *", after)
        want = int(datetime(2026, 9, 26, 10, 15,
                            tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(got, want)
        # 2026-09-26 is a Saturday (cron dow 6); next Sunday (0) at 09:00
        got = next_fire("0 9 * * 0", after)
        want = int(datetime(2026, 9, 27, 9, 0,
                            tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(got, want)

    def test_bad_expressions_rejected(self):
        from schedules import parse_expression
        for bad in ("* * * *", "61 * * * *", "* * * * 9", "a * * * *"):
            with self.assertRaises(ValueError):
                parse_expression(bad)


class TestSchedules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_fire_and_caps_frozen(self):
        from schedules import ScheduleRunner
        runner = ScheduleRunner(self.runs, self.mgr)
        runner.create("30 * * * *", "scheduled goal",
                      capabilities={"allow_commands": []},
                      steps=STEPS, schedule_id="sched-1",
                      created_ms=BASE_MS)
        now = BASE_MS + 60 * 60 * 1000  # one hour later
        fired = runner.tick(now)
        self.assertEqual(fired, ["sched-1.slot-%d"
                                 % (BASE_MS + 30 * 60 * 1000)])
        self.mgr.run_all()
        outcomes = self.mgr.run_all()
        run_id = fired[0]
        self.assertEqual(outcomes.get(run_id), "finished")
        recs = read_journal(self.runs, run_id)
        verify_chain(recs)
        # the fired run's caps are exactly the recorded ones (plus the
        # unattended marker) — never more
        started = next(r for r in recs if r["type"] == "run.started")
        self.assertEqual(started["payload"]["capabilities"],
                         {"allow_commands": [], "unattended": True})
        # idempotent: the same slot never fires twice
        self.assertEqual(runner.tick(now), [])

    def test_delete_stops_firing(self):
        from schedules import ScheduleRunner
        runner = ScheduleRunner(self.runs, self.mgr)
        runner.create("* * * * *", "every minute", steps=STEPS,
                      schedule_id="sched-2", created_ms=BASE_MS)
        now = BASE_MS + 5 * 60 * 1000
        runner.delete("sched-2")
        self.assertEqual(runner.tick(now), [])
        self.assertEqual(runner.list(), {})

    def test_quiet_hours_suppress_and_journal(self):
        from schedules import ScheduleRunner
        # quiet 22:00-06:00 UTC; fire attempt at 23:30
        created = int(datetime(2026, 9, 26, 22, 0,
                               tzinfo=timezone.utc).timestamp() * 1000)
        runner = ScheduleRunner(self.runs, self.mgr,
                                quiet_hours={"from": 22, "to": 6})
        runner.create("30 * * * *", "quiet goal", steps=STEPS,
                      schedule_id="sched-3", created_ms=created)
        now = int(datetime(2026, 9, 26, 23, 30,
                           tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(runner.tick(now), [])
        fired = [r for r in runner._records()
                 if r["type"] == "schedule.fired"]
        self.assertEqual(fired[0]["payload"].get("skipped"),
                         "quiet-hours")
        # after quiet hours the slot still fires (suppressed, not lost)
        morning = int(datetime(2026, 9, 27, 8, 30,
                               tzinfo=timezone.utc).timestamp() * 1000)
        self.assertEqual(len(runner.tick(morning)), 1)


class TestTriggers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_journal_trigger_fires_once_per_ref(self):
        from triggers import TriggerRegistry
        trig = TriggerRegistry(self.runs, self.mgr)
        trig.create("journal",
                    {"record_type": "sched.completed",
                     "payload": {"run_id": "seed",
                                 "outcome": "finished"}},
                    {"goal": "react to the seed", "steps": STEPS},
                    trigger_id="t-j")
        trig.check_journal(self.mgr.sysj.records)  # cursor init, no fires
        self.mgr.submit(RunSpec(goal="train seed", run_id="seed",
                                capabilities={"allow_commands": []},
                                steps=[{"kind": "final", "answer": "x"}],
                                clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        fired = trig.check_journal(self.mgr.sysj.records)
        self.assertEqual(len(fired), 1)
        self.mgr.run_all()
        run_id = fired[0]["run_id"]
        self.assertEqual(
            next(r for r in read_journal(self.runs, run_id)
                 if r["type"] == "run.finished")["payload"]["answer"],
            "scheduled work done")
        # same records again: no ref fires twice
        self.assertEqual(trig.check_journal(self.mgr.sysj.records), [])

    def test_file_trigger_and_idempotency(self):
        from triggers import TriggerRegistry
        watch_dir = os.path.join(self.runs, "inbox")
        os.makedirs(watch_dir)
        trig = TriggerRegistry(self.runs, self.mgr)
        trig.create("file", {"directory": watch_dir},
                    {"goal": "process inbox", "steps": STEPS},
                    trigger_id="t-f")
        with open(os.path.join(watch_dir, "drop-1.txt"), "w") as f:
            f.write("payload")
        fired = trig.check_files()
        self.assertEqual(len(fired), 1)
        self.mgr.run_all()
        self.assertEqual(len(trig.check_files()), 0)  # idempotent per ref

    def test_webhook_trigger(self):
        from triggers import TriggerRegistry
        trig = TriggerRegistry(self.runs, self.mgr)
        trig.create("webhook", {},
                    {"goal": "handle webhook", "steps": STEPS},
                    trigger_id="t-w")
        fired = trig.webhook("t-w", {"delivery_id": "d-1"})
        self.assertIsNotNone(fired)
        self.assertIsNone(trig.webhook("t-unknown", {}))
        self.mgr.run_all()

    def test_trigger_event_action_resumes_parked_run(self):
        from triggers import TriggerRegistry
        spec = RunSpec(goal="wait then finish", run_id="waiter",
                       capabilities={"allow_commands": []},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "run.wait", "event": "data-ready"}},
                           {"kind": "final", "answer": "resumed!"}],
                       clock=LogicalClock(BASE_MS))
        self.mgr.submit(spec)
        outcomes = self.mgr.run_all()
        self.assertEqual(outcomes["waiter"], "parked")
        self.assertEqual(self.mgr.parked_runs(), {"waiter": "data-ready"})
        trig = TriggerRegistry(self.runs, self.mgr)
        trig.create("webhook", {}, {"event": "data-ready"},
                    trigger_id="t-e")
        trig.webhook("t-e", {"delivery_id": "go"})
        self.mgr.run_all()
        recs = read_journal(self.runs, "waiter")
        self.assertEqual(recs[-1]["type"], "run.finished")
        self.assertEqual(recs[-1]["payload"]["answer"], "resumed!")


class TestDurableWaiting(unittest.TestCase):
    """M23-2: parking survives a full manager restart."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parked_run_resumes_after_restart(self):
        spec = RunSpec(goal="wait then finish", run_id="durable",
                       capabilities={"allow_commands": []},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "run.wait", "event": "restart-me"}},
                           {"kind": "final", "answer": "durable done"}],
                       clock=LogicalClock(BASE_MS))
        mgr1 = RunManager(self.runs, max_workers=1)
        mgr1.submit(spec)
        self.assertEqual(mgr1.run_all()["durable"], "parked")
        del mgr1  # the process "dies"

        mgr2 = RunManager(self.runs, max_workers=1)
        self.assertEqual(mgr2.parked_runs(), {"durable": "restart-me"})
        # the journal remembers the parking; the caller supplies the spec
        mgr2.resume_event("restart-me", specs={"durable": spec})
        outcomes = mgr2.run_all()
        self.assertEqual(outcomes["durable"], "finished")
        recs = read_journal(self.runs, "durable")
        types = [r["type"] for r in recs]
        self.assertEqual(types[-1], "run.finished")
        self.assertIn("run.parked", types)
        # the resume is journaled (M21-4 redelivery semantics)
        parked_idx = types.index("run.parked")
        self.assertIn("run.resumed", types[parked_idx:])
        verify_chain(recs)


class TestUnattendedGuards(unittest.TestCase):
    """M23-3: unattended runs fail closed on ask; pre-approval admits."""

    def test_unattended_ask_denied_by_monitor(self):
        from monitor import decide
        intent = {"kind": "run_command", "argv": ["curl", "x"]}
        caps = {"allow_commands": [], "unattended": True,
                "ask_on": {"intents": ["run_command"]}}
        result = decide(intent, caps)
        self.assertEqual(result["decision"], "deny")
        self.assertIn("fail-closed", result["reason"])

    def test_unattended_preapproved_admitted(self):
        from monitor import decide
        intent = {"kind": "run_command", "argv": ["echo", "hi"]}
        caps = {"allow_commands": [], "unattended": True,
                "ask_preapproved": ["run_command"],
                "ask_on": {"intents": ["run_command"]}}
        result = decide(intent, caps)
        self.assertEqual(result["decision"], "admit")

    def test_attended_runs_still_ask(self):
        from monitor import decide
        intent = {"kind": "run_command", "argv": ["curl", "x"]}
        caps = {"allow_commands": [],
                "ask_on": {"intents": ["run_command"]}}
        self.assertEqual(decide(intent, caps)["decision"], "ask")

    def test_unattended_scheduled_run_denies_on_record(self):
        from schedules import ScheduleRunner
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = os.path.join(tmp.name, "runs")
        mgr = RunManager(runs, max_workers=1)
        runner = ScheduleRunner(runs, mgr)
        asky = [{"kind": "intent", "intent": {
            "kind": "run_command", "argv": ["curl", "https://x.example"]}},
            {"kind": "final", "answer": "done"}]
        runner.create("* * * * *", "asky schedule",
                      capabilities={"allow_commands": [],
                                    "ask_on": {"intents":
                                               ["run_command"]}},
                      steps=asky, schedule_id="sched-guard",
                      created_ms=BASE_MS)
        runner.tick(BASE_MS + 120 * 1000)
        mgr.run_all()
        recs = read_journal(runs, "sched-guard.slot-%d"
                            % (BASE_MS + 60 * 1000))
        denial = next(r for r in recs if r["type"] == "intent.denied")
        self.assertIn("fail-closed", denial["payload"]["reason"])
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))


class TestWatchLoop(unittest.TestCase):
    """M23-4: one process, one tick, everything happens."""

    def test_tick_fires_schedules_and_triggers_and_drains(self):
        from schedules import ScheduleRunner  # noqa: F401
        from watch import WatchLoop
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = os.path.join(tmp.name, "runs")
        loop = WatchLoop(runs)
        loop.schedules.create("* * * * *", "watched schedule",
                              capabilities={"allow_commands": []},
                              steps=STEPS, schedule_id="wl-1",
                              created_ms=BASE_MS)
        watch_dir = os.path.join(runs, "inbox")
        os.makedirs(watch_dir)
        loop.triggers.create("file", {"directory": watch_dir},
                             {"goal": "process a drop", "steps": STEPS},
                             trigger_id="wl-file")
        with open(os.path.join(watch_dir, "a.txt"), "w") as f:
            f.write("x")
        loop.tick(BASE_MS + 120 * 1000)  # one tick drives everything
        outcomes = loop.manager.run_all()
        self.assertTrue(any(v == "finished" for v in outcomes.values()))
        # clean stop semantics
        loop.stop()
        verify_chain(loop.manager.sysj.records)


if __name__ == "__main__":
    unittest.main()
