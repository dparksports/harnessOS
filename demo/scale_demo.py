#!/usr/bin/env python3
"""M13 scale demo: the distributed system under stress.
BEAT 1  federation: two instances exchange facts and skills
BEAT 2  scale: 50 concurrent runs, all chains verified
BEAT 3  stress: concurrent registrations under load
Run: .venv/bin/python demo/scale_demo.py
"""
import json, os, shutil, sys, concurrent.futures
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from federation import Federation
from registry import Registry
from scheduler import RunManager, RunSpec
from ledger import LogicalClock, verify_chain
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
ROOT = os.path.join(REPO, "runs", "scale-demo")

def main():
    shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(ROOT, exist_ok=True)
    gossip = os.path.join(ROOT, "gossip")
    fed_a = Federation(os.path.join(ROOT, "alpha"), gossip, "alpha")
    fed_b = Federation(os.path.join(ROOT, "beta"), gossip, "beta")
    reg_a = Registry(os.path.join(ROOT, "alpha"))
    reg_b = Registry(os.path.join(ROOT, "beta"))
    # BEAT 1: federation
    skill = {"steps": [{"kind": "final", "answer": "shared"}],
             "required_capabilities": {}, "params": []}
    fed_a.publish_skill("shared-greet", skill)
    imported = fed_b.import_skills(reg_b)
    assert imported == 1
    fed_b.publish_fact({"claim_id": "sha256:demo", "passed": True})
    imported = fed_a.import_facts(reg_a)
    assert imported >= 1
    print("BEAT 1  federation: alpha<->beta exchanged skill + fact")
    # BEAT 2: 50 concurrent runs
    mgr = RunManager(ROOT, max_workers=4)
    for i in range(50):
        mgr.submit(RunSpec(goal=f"g{i}", run_id=f"s-{i}",
            capabilities={"allow_commands": []},
            steps=[{"kind": "final", "answer": f"done {i}"}],
            clock=LogicalClock(BASE_MS)))
    outcomes = mgr.run_all(max_workers=4)
    assert all(o == "finished" for o in outcomes.values())
    verify_chain(mgr.sysj.records)
    print(f"BEAT 2  scale:      50 concurrent runs, all finished, chain OK")
    # BEAT 3: concurrent registrations
    def batch(b):
        for i in range(10):
            mgr.registry.register("dataset", f"ds-{b}-{i}",
                {"rows": [{"x": [i], "y": float(i)}]}, created_by=f"w{b}")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(batch, b) for b in range(4)]
        concurrent.futures.wait(futures)
    datasets = mgr.registry.all("dataset")
    print(f"BEAT 3  stress:     {len(datasets)} datasets registered concurrently")
    print("SCALE DEMO: PASS")

if __name__ == "__main__":
    main()
