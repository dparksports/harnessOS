#!/usr/bin/env python3
"""M13 demo: scale and federation — two instances exchange facts and skills.
Run: .venv/bin/python demo/federation_demo.py
"""
import json, os, shutil, sys
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from federation import Federation
from registry import Registry
from scheduler import RunManager, RunSpec
from ledger import LogicalClock, verify_chain
from learning import cost_curve
from profiler import profile_journal
from memory import MemoryIndex
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
SKILL = {"steps": [{"kind": "final", "answer": "federated greeting"}],
         "required_capabilities": {"allow_commands": [], "allow_read_paths": [],
                                   "allow_domains": []}, "params": []}

def main():
    root = os.path.join(REPO, "runs", "federation-demo")
    gossip = os.path.join(root, "gossip")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root, exist_ok=True)
    fed_a = Federation(os.path.join(root, "alpha"), gossip, "alpha")
    fed_b = Federation(os.path.join(root, "beta"), gossip, "beta")
    reg_a = Registry(os.path.join(root, "alpha"))
    reg_b = Registry(os.path.join(root, "beta"))
    reg_a.register("dataset", "ds", {"rows": [{"x": [0.5], "y": 2.0}]}, "prep")
    reg_a.register("skill", "alpha-greet", SKILL, "alpha")
    reg_b.register("fact", "fact:beta:1", {"claim_id": "sha256:beta1",
                   "passed": True}, "beta")
    n_a = len(reg_a.all("dataset")) + len(reg_a.all("skill"))
    n_b = len(reg_b.all("skill"))
    fed_a.publish_skill("alpha-greet", SKILL)
    imported_skills = fed_b.import_skills(reg_b)
    imported_facts = fed_b.import_facts(reg_b)
    fed_b.publish_fact({"claim_id": "sha256:beta1", "passed": True})
    fed_a.import_facts(reg_a)
    assert reg_b.by_name("alpha-greet") is not None
    assert reg_a.all("fact")
    print(f"FEDERATION: alpha published 1 skill, beta imported {imported_skills}")
    print(f"FEDERATION: beta published 1 fact, alpha imported {imported_facts}")
    verify_chain(reg_a._all_records())
    verify_chain(reg_b._all_records())
    print("chains OK: alpha + beta verified")
    print("FEDERATION DEMO: PASS")

if __name__ == "__main__":
    main()
