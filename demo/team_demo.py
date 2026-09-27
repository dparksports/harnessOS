#!/usr/bin/env python3
"""M1 demo: team_demo — one parent fans out three children under governance.

Proves: the system ledger, concurrent fan-out, capability narrowing (child ⊆
parent, no allow_spawn), budget enforcement (one child is descheduled), and
the profiler. Run: .venv/bin/python demo/team_demo.py
"""

import json
import os
import shutil
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from profiler import profile_journal  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
NOTES_DIR = os.path.join(REPO, "runs", "team-notes")
NOTES = {
    1: "note one: the scheduler journals itself",
    2: "note two: children never exceed parent capabilities",
    3: "note three: budgets are enforced, not suggested",
}


def spawn_step(i):
    return {"kind": "intent", "intent": {
        "kind": "spawn_run",
        "child_goal": f"summarize note-{i}",
        "child_steps": [
            {"kind": "intent", "intent": {
                "kind": "read_file",
                "path": os.path.join(NOTES_DIR, f"note-{i}.txt")}},
            {"kind": "intent", "intent": {
                "kind": "write_file", "path": f"summary-{i}.md",
                "content": NOTES[i] + "\n"}},
            {"kind": "final", "answer": f"summary-{i}.md written"},
        ],
        "child_capabilities": {"allow_read_paths": [NOTES_DIR]},
        **({"child_max_total_tokens": 10} if i == 2 else {}),
    }}


def main():
    for name in os.listdir(os.path.join(REPO, "runs")):
        if name.startswith("team-"):
            shutil.rmtree(os.path.join(REPO, "runs", name),
                          ignore_errors=True)
    os.makedirs(NOTES_DIR, exist_ok=True)
    for i, text in NOTES.items():
        with open(os.path.join(NOTES_DIR, f"note-{i}.txt"), "w") as f:
            f.write(text + "\n")

    manager = RunManager(os.path.join(REPO, "runs"), max_workers=3)
    manager.submit(RunSpec(
        goal="summarize three notes with a team of children",
        run_id="team-parent",
        capabilities={"allow_spawn": True,
                      "allow_read_paths": [NOTES_DIR]},
        steps=[spawn_step(1), spawn_step(2), spawn_step(3),
               {"kind": "final", "answer": "team complete"}],
        clock=LogicalClock(BASE_MS)))
    outcomes = manager.run_all()

    for i in (1, 3):
        child_id = f"team-parent.child-intent-{i}"
        assert outcomes[child_id] == "finished", (child_id, outcomes)
        assert os.path.isfile(os.path.join(
            REPO, "runs", child_id, "workspace", f"summary-{i}.md"))
    assert outcomes["team-parent.child-intent-2"] == "budget_exhausted", \
        "the small-budget child must be descheduled"
    assert outcomes["team-parent"] == "finished"

    with open(os.path.join(REPO, "runs", "team-parent",
                           "journal.jsonl")) as f:
        parent = [json.loads(line) for line in f if line.strip()]
    for rec in parent:
        if rec["type"] == "run.started":
            assert rec["payload"]["capabilities"].get("allow_spawn") is True
    for i in (1, 2, 3):
        child_id = f"team-parent.child-intent-{i}"
        with open(os.path.join(REPO, "runs", child_id, "journal.jsonl")) as f:
            child = [json.loads(line) for line in f if line.strip()]
        for rec in child:
            if rec["type"] == "run.started":
                assert "allow_spawn" not in rec["payload"]["capabilities"], \
                    f"{child_id} inherited allow_spawn"
    verify_chain(manager.sysj.records)

    print("BEAT 1  fan-out:   team-parent spawned 3 children "
          "(capability-narrowed, no allow_spawn)")
    print("BEAT 2  narrowing: children read shared notes only via "
          "allow_read_paths grants")
    print("BEAT 3  budget:    child 2 (max_total_tokens=10) -> "
          "budget_exhausted, descheduled mid-fan-out")
    print(f"outcomes: {outcomes}")
    for run_id in ("team-parent", "team-parent.child-intent-1",
                   "team-parent.child-intent-2"):
        with open(os.path.join(REPO, "runs", run_id, "journal.jsonl")) as f:
            records = [json.loads(line) for line in f if line.strip()]
        report = profile_journal(records)
        if report["available"]:
            print(f"profile {run_id}: in={report['totals']['in']} "
                  f"out={report['totals']['out']} "
                  f"top_lever={report['top_lever']}")
        else:
            print(f"profile {run_id}: {report['reason']}")
    print("TEAM DEMO: PASS")


if __name__ == "__main__":
    main()
