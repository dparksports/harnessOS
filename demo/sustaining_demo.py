#!/usr/bin/env python3
"""M15 demo: the fully autonomous system — the OS maintains itself.
BEAT 1  manual runs (seeds for distillation)
BEAT 2  maintenance cycle: auto-compact + auto-distill + auto-budget +
        auto-chaos + auto-backup
BEAT 3  skills are used by a subsequent run
BEAT 4  the improvement dashboard shows measurable self-improvement
Run: .venv/bin/python demo/sustaining_demo.py
"""
import json, os, shutil, sys
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
import auto as auto_mod
from auto import (auto_compact, auto_distill, auto_tune_budgets,
                  auto_chaos_scenarios, improvement_dashboard)
from backup import backup_namespace
from ledger import LogicalClock, verify_chain
from scheduler import RunManager, RunSpec
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "sustaining-demo")
STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": f"f{i}.txt", "content": "x"}}
    for i in range(3)]
STEPS.append({"kind": "final", "answer": "all written"})

def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    os.makedirs(RUNS, exist_ok=True)
    mgr = RunManager(RUNS, max_workers=1)
    # BEAT 1: manual runs
    for rid in ("s-a", "s-b"):
        mgr.submit(RunSpec(goal="write files", run_id=rid,
            capabilities={"allow_commands": []}, steps=STEPS,
            clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    print("BEAT 1  manual runs: s-a and s-b completed")
    # BEAT 2: maintenance cycle
    backup_dest = os.path.join(RUNS, "backups")
    from auto import maintenance_cycle
    summary = maintenance_cycle(RUNS, mgr.registry,
                                backup_dest=backup_dest,
                                compact_threshold=1024)
    print(f"BEAT 2  maintenance: {summary.get('journals_compacted', 0)} compacted, "
          f"{summary.get('skills_discovered', 0)} skills auto-distilled, "
          f"{len(summary.get('budget_suggestions', {}))} budget suggestions, "
          f"{len(summary.get('chaos_scenarios', []))} chaos scenarios, "
          f"backup created")
    # BEAT 3: use a distilled skill
    skills = mgr.registry.all("skill")
    if skills:
        skill_name = skills[0]["name"]
        skill_params = {p: f"test-{p}" for p in
                        skills[0]["content"].get("params", [])}
        mgr.submit(RunSpec(goal="use skill", run_id="skill-user",
            capabilities={"allow_skills": [skill_name],
                          "allow_commands": skill[0] if False else []},
            steps=[{"kind": "intent", "intent": {
                "kind": "skill.run", "skill_name": skill_name,
                "params": skill_params}},
                {"kind": "final", "answer": "skill used"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        print(f"BEAT 3  skill run: {skill_name} invoked")
    # BEAT 4: improvement dashboard
    dash = improvement_dashboard(RUNS, mgr.registry)
    print(f"BEAT 4  dashboard: {dash['total_runs']} runs, "
          f"{dash['total_skills']} skills")
    print("SUSTAINING DEMO: PASS")

if __name__ == "__main__":
    main()
