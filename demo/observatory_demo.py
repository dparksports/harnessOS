#!/usr/bin/env python3
"""M34 demo: the observatory — one trace id threads the whole causal
story, local and remote.

BEAT 1  branch:     a root run spawns two children
BEAT 2  cross:      one child dispatches a remote leg to node beta
BEAT 3  follow:     one trace query renders the whole tree — outcomes,
                    durations, spend per segment, totals
Run: .venv/bin/python demo/observatory_demo.py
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

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "observatory-demo")


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    from fleet import Fleet, PeerWorker

    a_dir = os.path.join(RUNS, "alpha")
    b_dir = os.path.join(RUNS, "beta")
    mgr_a = RunManager(a_dir, max_workers=1)
    mgr_b = RunManager(b_dir, max_workers=1)
    fleet = Fleet(RUNS)
    manifest_b = fleet.register(b_dir, name="beta")

    # BEAT 1 — a root run spawns two children
    mgr_a.submit(RunSpec(
        goal="the nightly pipeline", run_id="pipeline",
        capabilities={"allow_spawn": True},
        steps=[
            {"kind": "intent", "intent": {
                "kind": "spawn_run", "child_goal": "ingest the data",
                "child_steps": [
                    {"kind": "intent", "intent": {
                        "kind": "write_file", "path": "ingested.txt",
                        "content": "data"}},
                    {"kind": "final", "answer": "ingest done"}],
                "child_capabilities": {"allow_commands": []}}},
            {"kind": "intent", "intent": {
                "kind": "spawn_run", "child_goal": "await the digest",
                "child_steps": [
                    {"kind": "intent", "intent": {
                        "kind": "run.wait",
                        "event": "digest-ready"}},
                    {"kind": "final", "answer": "digest confirmed"}],
                "child_capabilities": {}},
                },
            {"kind": "final", "answer": "pipeline root finished"}],
        clock=LogicalClock(BASE_MS)))
    mgr_a.run_all()
    print("BEAT 1  branch:     pipeline spawned two children; the deep "
          "child wants a remote analysis")

    # BEAT 2 — a dispatch crosses machines inside the tree; the parked
    # child waits for the digest event that fires when it returns
    job_id = fleet.dispatch(
        a_dir, manifest_b["node_id"], goal="remote analysis",
        steps=[{"kind": "final", "answer": "beta analyzed it"}],
        capability_ceiling={"allow_commands": []},
        job_id="pipeline-analysis-1", trace_id="pipeline")
    PeerWorker(RUNS, b_dir, name="beta").work_one()
    fleet.poll(a_dir, job_id)
    print(f"BEAT 2  cross:      dispatched {job_id} to beta; the receipt "
          "came home")

    # BEAT 3 — one trace, the whole story
    from trace import TraceQuery
    query = TraceQuery(a_dir)
    tree = query.follow("pipeline")
    assert tree is not None and tree["totals"]["segments"] >= 4
    for line in query.trace_text(tree):
        print(f"    {line}")
    for name in sorted(os.listdir(a_dir)):
        jp = os.path.join(a_dir, name, "journal.jsonl")
        if os.path.isfile(jp):
            verify_chain([json.loads(l) for l in open(jp) if l.strip()])
    verify_chain(mgr_a.sysj.records)
    verify_chain(mgr_b.sysj.records)
    print("chains OK: alpha and beta verified — one trace, two machines")
    print("OBSERVATORY DEMO: PASS")


if __name__ == "__main__":
    main()
