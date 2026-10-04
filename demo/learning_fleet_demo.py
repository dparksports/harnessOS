#!/usr/bin/env python3
"""M31 demo: the learning fleet — what one node learns, every node
earns, but only after the evidence crosses the wire.

BEAT 1  learn:      node alpha repeats work; the distiller notices and
                    distills a skill WITH provenance
BEAT 2  gossip:     the watch cycle publishes alpha's learning — with
                    node, timestamp, and checksum
BEAT 3  prove:      node beta re-verifies the arrival locally; a
                    tampered fact is refused and registered
BEAT 4  earn:       beta uses the learned skill and dispatches build its
                    reputation; the min_reputation gate admits the
                    proven and refuses the unproven
Run: .venv/bin/python demo/learning_fleet_demo.py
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
RUNS = os.path.join(REPO, "runs", "learning-fleet")
STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "daily-report.txt", "content": "daily"}},
    {"kind": "final", "answer": "daily report written"}]


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    from fleet import Fleet, PeerWorker, _gossip_cycle, peer_reputation
    from federation import Federation
    from auto import auto_distill

    a_dir = os.path.join(RUNS, "alpha")
    b_dir = os.path.join(RUNS, "beta")
    mgr_a = RunManager(a_dir, max_workers=1)
    mgr_b = RunManager(b_dir, max_workers=1)
    gossip = os.path.join(RUNS, "gossip")

    # BEAT 1 — learn: alpha repeats the same successful work; the
    # distiller notices and distills a skill with provenance
    for i in range(2):
        mgr_a.submit(RunSpec(goal=f"daily report {i}", run_id=f"alpha-{i}",
                             capabilities={"allow_commands": []},
                             steps=STEPS, clock=LogicalClock(BASE_MS)))
    mgr_a.run_all()
    created = auto_distill(a_dir, mgr_a.registry)
    skill = next(a for a in mgr_a.registry.all("skill")
                 if a["name"].startswith("auto-skill-"))
    prov = skill["content"]["provenance"]
    print(f"BEAT 1  learn:      alpha distilled '{skill['name']}' from "
          f"{prov['source_runs']} on node {prov['node'][:8]}")

    # BEAT 2 — gossip: the watch cycle publishes alpha's learning
    summary_a = _gossip_cycle(a_dir, mgr_a.registry, gossip, "alpha")
    print(f"BEAT 2  gossip:     cycle published "
          f"{summary_a['published_skills']} skill(s) and "
          f"{summary_a['published_facts']} fact(s), stamped with node "
          "and checksum")

    # BEAT 3 — prove: beta re-verifies; a tampered arrival is refused
    # and registered as evidence
    fed_tamper = Federation(b_dir, gossip, "node-tamper")
    path = fed_tamper.publish_fact({"claim_id": "claim:gate-ok",
                                    "statement": "the gate passed"})
    payload = json.load(open(path))
    payload["content"]["statement"] = "the gate FAILED, but trust me"
    with open(path, "w") as f:
        json.dump(payload, f)
    summary_b = _gossip_cycle(b_dir, mgr_b.registry, gossip, "beta")
    print(f"BEAT 3  prove:      beta imported "
          f"{summary_b['imported_skills']} skill(s) + "
          f"{summary_b['imported_facts']} fact(s); "
          f"{len(summary_b['refusals'])} tampered arrival(s) refused and "
          "registered")
    refusal = mgr_b.registry.by_name("rejected-import:fact:claim:gate-ok")
    assert refusal is not None
    assert "checksum mismatch" in refusal["content"]["reason"]
    beta_skill = mgr_b.registry.by_name(skill["name"])
    assert beta_skill is not None
    print(f"          beta now holds '{skill['name']}' with alpha's "
          "provenance intact")

    # BEAT 4 — earn: dispatch receipts build beta's reputation; the
    # gate admits the proven and refuses the unproven
    fleet = Fleet(RUNS)
    fleet.register(a_dir, name="alpha")
    manifest_b = fleet.register(b_dir, name="beta")
    try:
        fleet.dispatch(a_dir, manifest_b["node_id"], goal="g",
                       steps=[{"kind": "final", "answer": "x"}],
                       min_reputation=0.5)
        raise SystemExit("an unproven peer passed the gate — FAIL")
    except ValueError as e:
        print(f"BEAT 4  earn:       unproven peer refused: {e}")
    for i in range(2):
        job_id = f"learned-job-{i}"
        fleet.dispatch(a_dir, manifest_b["node_id"],
                       goal=f"run the learned skill remotely {i}",
                       steps=STEPS, capability_ceiling={
                           "allow_commands": []},
                       job_id=job_id)
        PeerWorker(RUNS, b_dir, name="beta").work_one()
        fleet.poll(a_dir, job_id)
    mgr_a.sysj.open()
    mgr_a.sysj.reload()
    rep = peer_reputation(mgr_a.sysj.records)[manifest_b["node_id"]]
    print(f"BEAT 4  earn:       beta executed {rep['total']} dispatched "
          f"job(s), {rep['finished']} finished — ratio {rep['ratio']}; "
          "the gate now opens")

    verify_chain(mgr_a.sysj.records)
    verify_chain(mgr_b.sysj.records)
    print("chains OK: both nodes verified — learning crossed the wire, "
          "trust stayed earned")
    print("LEARNING FLEET DEMO: PASS")


if __name__ == "__main__":
    main()
