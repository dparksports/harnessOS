#!/usr/bin/env python3
"""M23 demo: the always-on OS — the system runs when nobody is watching.

BEAT 1  schedule:   a cron-style schedule fires a governed run
BEAT 2  trigger:    a file drop wakes a run with the event as params
BEAT 3  restart:    a run parks on an event, the loop is DESTROYED and
                    rebuilt, and the rebuilt process resumes the parked
                    run with the resume journaled
BEAT 4  guard:      an unattended run that asks is fail-closed denied
                    on the record
Run: .venv/bin/python demo/overnight_demo.py
"""
import json
import os
import shutil
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from watch import WatchLoop  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, 10, 0, tzinfo=timezone.utc)
              .timestamp() * 1000)  # a Saturday, 10:00 UTC
RUNS = os.path.join(REPO, "runs", "overnight-demo")

STEPS = [{"kind": "final", "answer": "unattended work done"}]
PARK_SPEC = RunSpec(goal="wait for the nightly data", run_id="waiter",
                    capabilities={"allow_commands": []},
                    steps=[{"kind": "intent", "intent": {
                        "kind": "run.wait", "event": "data-ready"}},
                        {"kind": "final", "answer": "resumed overnight"}],
                    clock=LogicalClock(BASE_MS))


def read_journal(run_id):
    jp = os.path.join(RUNS, run_id, "journal.jsonl")
    if not os.path.isfile(jp):
        return []
    with open(jp) as f:
        return [json.loads(line) for line in f if line.strip()]


def finished_answer(run_id):
    return next(r for r in read_journal(run_id)
                if r["type"] == "run.finished")["payload"]["answer"]


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    mgr = RunManager(RUNS, max_workers=2)
    loop = WatchLoop(RUNS, manager=mgr)

    # BEAT 1 — schedule: hourly digest fires without anyone pressing go
    loop.schedules.create("30 * * * *", "hourly digest",
                          capabilities={"allow_commands": []},
                          steps=STEPS, schedule_id="digest",
                          created_ms=BASE_MS)
    loop.tick(BASE_MS + 3600 * 1000)  # 11:00 tick: the 10:30 slot is due
    print(f"BEAT 1  schedule:   digest fired unattended -> "
          f"'{finished_answer('digest.slot-%d' % (BASE_MS + 30 * 60 * 1000))}'")

    # BEAT 2 — trigger: a file drop wakes a run
    inbox = os.path.join(RUNS, "inbox")
    os.makedirs(inbox, exist_ok=True)
    loop.triggers.create("file", {"directory": inbox},
                         {"goal": "process the drop", "steps": STEPS},
                         trigger_id="inbox-watch")
    with open(os.path.join(inbox, "batch-42.txt"), "w") as f:
        f.write("the nightly batch")
    loop.tick(BASE_MS + 3660 * 1000)
    fired = [r for r in loop.triggers._records()
             if r["type"] == "trigger.fired"]
    drop_run = fired[0]["payload"]["run_id"]
    print(f"BEAT 2  trigger:    file drop fired {drop_run} -> "
          f"'{finished_answer(drop_run)}'")

    # BEAT 3 — restart: park, destroy everything, rebuild, resume
    mgr.submit(PARK_SPEC)
    mgr.run_all()
    assert mgr.parked_runs() == {"waiter": "data-ready"}
    print("BEAT 3  restart:    waiter parked on 'data-ready'; "
          "the loop and its process are DESTROYED")
    del loop, mgr  # simulates a full restart — memory is gone

    mgr2 = RunManager(RUNS, max_workers=2)
    assert mgr2.parked_runs() == {"waiter": "data-ready"}, \
        "the journal must remember the parking across the restart"
    loop2 = WatchLoop(RUNS, manager=mgr2)
    loop2.triggers.create("webhook", {}, {"event": "data-ready"},
                          trigger_id="nightly-data")
    loop2.triggers.webhook("nightly-data", {"delivery_id": "tonight"})
    # the journal remembered the parking; the rebuilt process supplies
    # the run's model again
    mgr2.resume_event("data-ready", specs={"waiter": PARK_SPEC})
    mgr2.run_all()
    types = [r["type"] for r in read_journal("waiter")]
    assert types[-1] == "run.finished"
    assert "run.resumed" in types[types.index("run.parked"):]
    print("BEAT 3  restart:    rebuilt loop fired the event; waiter "
          "resumed -> "
          f"'{finished_answer('waiter')}'; resume journaled")

    # BEAT 4 — guard: an unattended run that asks is denied, on the record
    asky = [{"kind": "intent", "intent": {
        "kind": "run_command", "argv": ["curl", "https://x.example"]}},
        {"kind": "final", "answer": "done"}]
    loop2.schedules.create("* * * * *", "asky unattended job",
                           capabilities={"allow_commands": [],
                                         "ask_on": {"intents":
                                                    ["run_command"]}},
                           steps=asky, schedule_id="asky",
                           created_ms=BASE_MS)
    loop2.tick(BASE_MS + 3720 * 1000)
    asky_run = "asky.slot-%d" % (BASE_MS + 60 * 1000)
    recs = read_journal(asky_run)
    denial = next(r for r in recs if r["type"] == "intent.denied")
    assert "fail-closed" in denial["payload"]["reason"]
    assert not any(r["type"] == "effect.executed" for r in recs)
    print("BEAT 4  guard:      unattended ask DENIED on the record "
          f"({denial['payload']['reason']})")

    verify_chain(mgr2.sysj.records)
    verify_chain(loop2.schedules.journal.records)
    verify_chain(loop2.triggers.journal.records)
    print("chains OK: system, schedule, and trigger journals verified")
    print("OVERNIGHT DEMO: PASS")


if __name__ == "__main__":
    main()
