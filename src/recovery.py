"""M37: the recovery drill — component-level recovery.

The M8 chaos matrix proved RUNS resume. This module lifts the same
guarantee to COMPONENTS: when the watch loop, a trigger, or a schedule
fire is killed between "journaled intent" and "finished work", the
ledger remembers — and `reconcile` replays the unfinished work exactly
once on the next start. Every recovery decision is derived from disk
(through ledger.read_history, so a compacted system journal still
tells the truth).

Rules:
  - a schedule.fired run_id with no sched.completed in the system
    journal is re-submitted with the schedule's recorded steps/caps
    (unattended, per M23-3)
  - a trigger.fired run_id with no sched.completed is re-submitted from
    the trigger's recorded action
  - a job claimed but never completed returns to the dispatch queue —
    once the claim is STALE (dispatch.Dispatcher.requeue_stale), never
    while a worker may still be executing it. Agreement with fencing
    (fencing.resume_effect_action): the re-queued job resumes the SAME
    run id on a node holding the previous attempt's journal, so a
    durable effect.commit without a receipt is SUPERSEDED there — never
    re-executed; a fresh intent may be proposed through the monitor.
Reconciliation is idempotent: already-finished work is never replayed.
"""

import os

from ledger import read_history
from schedules import ScheduleRunner
from triggers import TriggerRegistry


def _finished_run_ids(sysj_records):
    return {r["payload"].get("run_id") for r in sysj_records
            if r["type"] == "sched.completed"}


def reconcile_schedules(runs_dir, manager, sysj_records):
    """Re-submit fired-but-unfinished schedule slots. Returns the count."""
    runner = ScheduleRunner(runs_dir, manager)
    finished = _finished_run_ids(sysj_records)
    resent = 0
    for rec in runner._records():
        if rec["type"] != "schedule.fired":
            continue
        payload = rec["payload"]
        run_id = payload.get("run_id")
        if not run_id or run_id in finished:
            continue
        if payload.get("skipped"):
            continue
        schedule = runner.list().get(payload["schedule_id"])
        if schedule is None:
            continue
        caps = dict(schedule.get("capabilities") or {})
        caps["unattended"] = True
        from scheduler import RunSpec
        manager.submit(RunSpec(goal=schedule["goal"], run_id=run_id,
                               capabilities=caps,
                               steps=schedule.get("steps") or None,
                               max_total_tokens=schedule.get(
                                   "max_total_tokens")))
        resent += 1
    return resent


def reconcile_triggers(runs_dir, manager, sysj_records):
    """Re-submit fired-but-unfinished trigger runs. Returns the count."""
    registry = TriggerRegistry(runs_dir, manager)
    finished = _finished_run_ids(sysj_records)
    resent = 0
    for rec in registry._records():
        if rec["type"] != "trigger.fired":
            continue
        payload = rec["payload"]
        run_id = payload.get("run_id")
        if not run_id or run_id in finished:
            continue
        if payload.get("event"):
            # event firings resume parked runs; parked runs survive
            # restarts on their own (M23-2) — nothing to redo here
            continue
        trigger = registry.list().get(payload["trigger_id"])
        if trigger is None:
            continue
        action = trigger["action"]
        if "event" in action:
            continue
        from scheduler import RunSpec
        caps = dict(action.get("capabilities") or {})
        caps["unattended"] = True
        manager.submit(RunSpec(goal=action["goal"], run_id=run_id,
                               capabilities=caps,
                               steps=action.get("steps") or None,
                               max_total_tokens=action.get(
                                   "max_total_tokens")))
        resent += 1
    return resent


def reconcile_dispatch(dispatch_dir, max_age_s=None) -> int:
    """Rule 3: requeue dispatch claims that are actually stale — never a
    claim a live worker may still hold (see dispatch.Dispatcher.requeue_stale
    for the fencing agreement). Returns the number requeued."""
    if not dispatch_dir or not os.path.isdir(dispatch_dir):
        return 0
    from dispatch import Dispatcher
    return Dispatcher(dispatch_dir).requeue_stale(max_age_s=max_age_s)


def reconcile(runs_dir, manager, dispatch_dir=None, max_age_s=None) -> dict:
    """One reconciliation pass over a runs directory: replay everything
    the ledger says was started but never finished. Idempotent.
    `dispatch_dir` (a fleet's dispatch queue root) enables rule 3;
    `max_age_s` bounds how stale an abandoned claim must be."""
    manager.sysj.open()
    manager.sysj.reload()
    sysj_records = read_history(manager.sysj.path)
    schedules = reconcile_schedules(runs_dir, manager, sysj_records)
    triggers = reconcile_triggers(runs_dir, manager, sysj_records)
    requeued = reconcile_dispatch(dispatch_dir, max_age_s=max_age_s)
    return {"schedule_runs_replayed": schedules,
            "trigger_runs_replayed": triggers,
            "dispatch_jobs_requeued": requeued}
