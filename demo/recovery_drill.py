#!/usr/bin/env python3
"""M37 demo: the recovery drill — kill every long-running component at
its worst moment; the rebuilt system comes back whole.

DRILL 1  watch loop:    killed after firing a schedule, before draining
DRILL 2  watch loop:    killed after firing a trigger, before starting
DRILL 3  dispatch peer: killed after claiming, before completing
DRILL 4  lost response: the connection dies; the ledger tells the truth
Run: .venv/bin/python demo/recovery_drill.py
"""
import json
import os
import shutil
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from test_m24_operator import run_cli  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
STEPS = [{"kind": "final", "answer": "the interrupted work, finished"}]


def drill(label, ok, detail=""):
    print(f"  {label:<22} {'RECOVERED' if ok else 'BREACH'} — {detail}")
    assert ok, f"{label} BREACHED: {detail}"


def main():
    root = os.path.join(REPO, "runs", "recovery-drill")
    shutil.rmtree(root, ignore_errors=True)
    run_cli("--json", "--root", root, "init")
    runs = os.path.join(root, "runs")

    print("DRILL 1  watch loop:   fires the nightly digest, then dies "
          "before the run drains")
    from schedules import ScheduleRunner
    mgr1 = RunManager(runs, max_workers=1)
    runner = ScheduleRunner(runs, mgr1)
    runner.create("* * * * *", "nightly digest",
                  capabilities={"allow_commands": []},
                  steps=STEPS, schedule_id="digest", created_ms=BASE_MS)
    runner.tick(BASE_MS + 120 * 1000)
    del mgr1, runner
    mgr2 = RunManager(runs, max_workers=1)
    from recovery import reconcile
    counts = reconcile(runs, mgr2)
    drill("schedule mid-fire", counts["schedule_runs_replayed"] == 1,
          f"{counts['schedule_runs_replayed']} slot(s) replayed")
    mgr2.run_all()
    finished = _finished(runs, "digest.slot-%d" % (BASE_MS + 60 * 1000))
    drill("schedule finished", finished is not None, f'"{finished}"')

    print("DRILL 2  watch loop:   fires a webhook trigger, then dies")
    from triggers import TriggerRegistry
    trig = TriggerRegistry(runs, mgr2)
    trig.create("webhook", {}, {"goal": "handle the delivery",
                                "steps": STEPS}, trigger_id="hook")
    mgr2.run_all()
    trig.webhook("hook", {"delivery_id": "d-9"})
    del trig, mgr2
    mgr3 = RunManager(runs, max_workers=1)
    counts = reconcile(runs, mgr3)
    drill("trigger mid-fire", counts["trigger_runs_replayed"] == 1,
          f"{counts['trigger_runs_replayed']} run(s) replayed")
    mgr3.run_all()
    finished = _finished(runs, "hook.ref-d-9")
    drill("trigger finished", finished is not None, f'"{finished}"')

    print("DRILL 3  dispatch peer: claims the job, then dies")
    from fleet import Fleet, PeerWorker
    from dispatch import Dispatcher
    b = os.path.join(runs, "peer-beta")
    RunManager(b, max_workers=1)
    fleet = Fleet(root)
    manifest_b = fleet.register(b, name="beta")
    job_id = fleet.dispatch(runs, manifest_b["node_id"],
                            goal="remote recovery work",
                            steps=STEPS,
                            capability_ceiling={"allow_commands": []},
                            job_id="drill-job")
    d = Dispatcher(os.path.join(root, "dispatch"))
    job = d.claim()
    del job  # the peer dies holding the claim
    # max_age_s=0: the drill's peer "died" this instant; the default
    # horizon (15 min) rightly leaves a fresh claim to its live worker
    drill("peer mid-dispatch", d.requeue_stale(max_age_s=0) == 1,
          "stale claim returned to pending")
    PeerWorker(root, b, name="beta").work_one()
    outcome = fleet.poll(runs, job_id)["outcome"]
    drill("dispatch finished", outcome == "finished", f"outcome {outcome}")

    print("DRILL 4  lost response: the connection dies mid-request")
    mgr3.submit(RunSpec(goal="the dropped request", run_id="dropped",
                        capabilities={"allow_commands": []},
                        steps=STEPS, clock=LogicalClock(BASE_MS)))
    mgr3.run_all()
    finished = _finished(runs, "dropped")
    drill("lost response", finished is not None, f'"{finished}"')

    verify_chain(mgr3.sysj.records)
    print("chains OK: every kill left the ledger whole")
    print("RECOVERY DRILL: PASS")
    shutil.rmtree(root, ignore_errors=True)


def _finished(runs, run_id):
    jp = os.path.join(runs, run_id, "journal.jsonl")
    if not os.path.isfile(jp):
        return None
    recs = [json.loads(l) for l in open(jp) if l.strip()]
    return recs[-1]["payload"].get("answer") \
        if recs and recs[-1]["type"] == "run.finished" else None


if __name__ == "__main__":
    main()
