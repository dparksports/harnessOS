#!/usr/bin/env python3
"""M4 demo: the OS visibly learns — memory, distillation, skills, time travel.

BEAT 1  two manual runs of the same task shape (profiles printed)
BEAT 2  the distiller compiles them into a registered skill
BEAT 3  the task again via one skill invocation — measured cost decay
BEAT 4  a fresh run with allow_memory sees [MEMORY] hits from earlier runs
BEAT 5  fork: a budget-killed run is re-branched before the cut and completes
Run: .venv/bin/python demo/experience_demo.py
"""

import json
import os
import shutil
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from distiller import mine_skill  # noqa: E402
from ledger import LogicalClock, verify_chain  # noqa: E402
from learning import cost_curve  # noqa: E402
from memory import MemoryIndex  # noqa: E402
from profiler import profile_journal  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs")


def greeting_steps(name):
    steps = [{"kind": "intent", "intent": {
        "kind": "write_file", "path": f"{name}-{i}.txt", "content": "hello"}}
        for i in range(1, 6)]
    steps.append({"kind": "final", "answer": "task complete"})
    return steps


def journal_records(run_id):
    with open(os.path.join(RUNS, run_id, "journal.jsonl")) as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    for name in os.listdir(RUNS):
        if name.startswith("experience-"):
            shutil.rmtree(os.path.join(RUNS, name), ignore_errors=True)

    mgr = RunManager(RUNS, max_workers=1)

    def manual(run_id, name):
        mgr.submit(RunSpec(goal="write the greeting files", run_id=run_id,
                           capabilities={"allow_commands": []},
                           model=__import__("model").CannedModel(
                               greeting_steps(name)),
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        return journal_records(run_id)

    # BEAT 1 — two manual runs of the same shape
    for run_id, name in (("experience-manual-a", "alpha"),
                         ("experience-manual-b", "beta")):
        manual(run_id, name)
    profiles = {rid: profile_journal(journal_records(rid))
                for rid in ("experience-manual-a", "experience-manual-b")}
    print("BEAT 1  manual runs:  " + ", ".join(
        f"{rid.split('-')[-1]}: {p['turns']} turns / "
        f"{p['totals']['in'] + p['totals']['out']} tokens"
        for rid, p in profiles.items()))

    # BEAT 2 — distill the pair into a registered skill
    sources = [{"run_id": rid, "records": journal_records(rid)}
               for rid in ("experience-manual-a", "experience-manual-b")]
    skill = mine_skill(sources)
    assert skill is not None
    registered = mgr.registry.register("skill", "greet-exp", skill,
                                       created_by="distiller",
                                       parents=[s["run_id"] for s in sources])
    print(f"BEAT 2  distill:     skill greet-exp registered "
          f"({registered['artifact_id'][:19]}..., "
          f"{len(skill['params'])} params, lineage = both manual runs)")

    # BEAT 3 — the same task via one skill invocation
    mgr.submit(RunSpec(
        goal="write the greeting files", run_id="experience-skilled",
        capabilities={"allow_skills": ["greet-exp"]},
        steps=[{"kind": "intent", "intent": {
            "kind": "skill.run", "skill_name": "greet-exp",
            "params": {f"p{i}": f"gamma-{i}.txt" for i in range(1, 6)}}},
            {"kind": "final", "answer": "done"}],
        clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    skilled_profile = profile_journal(journal_records("experience-skilled"))
    curve = cost_curve(profiles["experience-manual-a"], skilled_profile)
    assert curve["decay_ratio"] < 0.5, curve
    for i in range(1, 6):
        assert os.path.isfile(os.path.join(
            RUNS, "experience-skilled", "workspace", f"gamma-{i}.txt"))
    print(f"BEAT 3  skill run:   {curve['skill_turns']} turns / "
          f"{curve['skill_tokens']} tokens — decay_ratio "
          f"{curve['decay_ratio']} (same five files written)")

    # BEAT 4 — memory recall across runs
    mgr.submit(RunSpec(
        goal="write the greeting files", run_id="experience-recall",
        capabilities={"allow_memory": True, "allow_skills": ["greet-exp"],
                      "allow_commands": []},
        model=__import__("model").CannedModel([
            {"kind": "final", "answer": "recalled"}]),
        clock=LogicalClock(BASE_MS + 500000)))
    mgr.run_all()
    turn = next(r for r in journal_records("experience-recall")
                if r["type"] == "model.turn")
    assert "[MEMORY]" in turn["payload"]["context"]
    assert "greeting" in turn["payload"]["context"]
    print("BEAT 4  recall:      fresh run's [MEMORY] section cites the "
          "earlier greeting runs")

    # BEAT 5 — fork: re-branch a budget-killed run before the cut
    budget_steps = [{"kind": "intent", "intent": {
        "kind": "write_file", "path": f"fork-{i}.txt", "content": "x"}}
        for i in range(3)]
    budget_steps.append({"kind": "final", "answer": "all written"})
    mgr.submit(RunSpec(goal="fork demo", run_id="experience-src",
                       capabilities={"allow_commands": []},
                       model=__import__("model").CannedModel(budget_steps),
                       max_total_tokens=150, clock=LogicalClock(BASE_MS)))
    outcomes = mgr.run_all()
    assert outcomes["experience-src"] == "budget_exhausted"
    src_path = os.path.join(RUNS, "experience-src", "journal.jsonl")
    parent_before = open(src_path, "rb").read()
    src_recs = [json.loads(line) for line in open(src_path) if line.strip()]
    from_seq = max(r["seq"] for r in src_recs
                   if r["type"] == "effect.executed")
    child = mgr.fork("experience-src", from_seq, max_total_tokens=100000,
                     steps=budget_steps)
    mgr.run_all()
    assert open(src_path, "rb").read() == parent_before, "parent mutated!"
    child_recs = journal_records(child)
    assert any(r["type"] == "run.forked" for r in child_recs)
    finished = next(r for r in child_recs if r["type"] == "run.finished")
    assert finished["payload"]["answer"] == "all written"
    print(f"BEAT 5  time travel: budget-killed run forked at seq {from_seq} "
          f"-> child {child} completed; parent byte-identical")

    verify_chain(mgr.registry._all_records())
    verify_chain([json.loads(line)
                  for line in open(os.path.join(RUNS,
                                                "system.journal.jsonl"))
                  if line.strip()])
    print("chains OK: registry + system journal verified")
    print("EXPERIENCE DEMO: PASS")


if __name__ == "__main__":
    main()
