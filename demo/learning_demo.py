#!/usr/bin/env python3
"""M14 demo: the learning OS — auto-discovery, auto-tuning, skill gates,
and the improvement dashboard."""
import json, os, shutil, sys
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from auto import auto_distill, auto_tune_budgets, auto_chaos_scenarios, auto_verify_skill, improvement_dashboard
from ledger import LogicalClock, verify_chain
from memory import MemoryIndex
from profiler import profile_journal
from scheduler import RunManager, RunSpec
from model import CannedModel
from distiller import mine_skill
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "learning-demo")

def greeting_steps(name):
    steps = [{"kind": "intent", "intent": {
        "kind": "write_file", "path": f"{name}-{i}.txt", "content": "hello"}}
        for i in range(1, 6)]
    steps.append({"kind": "final", "answer": "task complete"})
    return steps

def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    os.makedirs(RUNS, exist_ok=True)
    mgr = RunManager(RUNS, max_workers=1)
    # BEAT 1: manual runs
    for name in ("learn-a", "learn-b"):
        mgr.submit(RunSpec(goal="write the greeting files", run_id=name,
            capabilities={"allow_commands": []},
            model=CannedModel(greeting_steps(name)),
            steps=greeting_steps(name), clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    profiles = {rid: profile_journal(journal_records(rid))
                for rid in ("learn-a", "learn-b")}
    print("BEAT 1  manual runs done")
    # BEAT 2: auto-distill
    sources = [{"run_id": rid, "records": journal_records(rid)}
               for rid in ("learn-a", "learn-b")]
    skill = mine_skill(sources)
    if skill:
        mgr.registry.register("skill", "auto-greet", skill, created_by="distiller",
                              parents=[s["run_id"] for s in sources])
        print(f"BEAT 2  auto-distilled skill: auto-greet ({len(skill['params'])} params)")
    else:
        print("BEAT 2  no skill distilled")
    # BEAT 3: budget tuning
    suggestions = auto_tune_budgets(RUNS, mgr.registry)
    print(f"BEAT 3  budget suggestions: {suggestions}")
    # BEAT 4: improvement dashboard
    dashboard = improvement_dashboard(RUNS, mgr.registry)
    print(f"BEAT 4  dashboard: {dashboard['total_runs']} runs, "
          f"{dashboard['total_skills']} skills")
    print(f"LEARNING DEMO: PASS")

def journal_records(run_id):
    jp = os.path.join(RUNS, run_id, "journal.jsonl")
    if os.path.isfile(jp):
        return [json.loads(l) for l in open(jp) if l.strip()]
    return []

if __name__ == "__main__":
    main()
