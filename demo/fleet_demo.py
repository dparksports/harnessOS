#!/usr/bin/env python3
"""M28 demo: the fleet OS — two machines keeping the same books.

BEAT 1  announce:   two nodes name themselves; the fleet knows its peers
BEAT 2  gossip:     a verified fact travels from node alpha to node beta
BEAT 3  dispatch:   alpha sends a governed run to beta; beta executes it
                    under its OWN monitor; the receipt comes home
BEAT 4  one story:  fleet.merge interleaves both journals into one
                    auditable timeline; every chain verified in place
Run: .venv/bin/python demo/fleet_demo2.py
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
RUNS = os.path.join(REPO, "runs", "fleet-demo")
STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "fleet.txt", "content": "written by beta"}},
    {"kind": "final", "answer": "beta reports: work done"}]


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    from fleet import Fleet, PeerWorker
    from federation import Federation

    a_dir = os.path.join(RUNS, "alpha")
    b_dir = os.path.join(RUNS, "beta")
    mgr_a = RunManager(a_dir, max_workers=1)
    mgr_b = RunManager(b_dir, max_workers=1)
    fleet = Fleet(RUNS)
    alpha = fleet.register(a_dir, name="alpha")
    beta = fleet.register(b_dir, name="beta")
    print(f"BEAT 1  announce:   alpha={alpha['node_id']} "
          f"beta={beta['node_id']}; the fleet knows {len(fleet.nodes())} "
          "peers")

    # BEAT 2 — gossip: a verified fact crosses nodes
    gossip = os.path.join(RUNS, "gossip")
    fed_a = Federation(a_dir, gossip, alpha["node_id"])
    fed_b = Federation(b_dir, gossip, beta["node_id"])
    fed_a.publish_fact({"claim_id": "claim:dataset-v2-pinned",
                        "statement": "dataset ds-fleet passed its gate",
                        "confidence": 0.98})
    imported = fed_b.import_facts(mgr_b.registry) + \
        fed_b.import_skills(mgr_b.registry)
    assert imported >= 1
    print(f"BEAT 2  gossip:     {imported} fact(s) traveled alpha -> beta; "
          "beta's registry now holds them")

    # BEAT 3 — dispatch: work crosses machines, authority does not
    job_id = fleet.dispatch(a_dir, beta["node_id"], goal="write from afar",
                            steps=STEPS,
                            capability_ceiling={"allow_commands": []},
                            job_id="fleet-job-1")
    worker = PeerWorker(RUNS, b_dir, name="beta")
    receipt = worker.work_one()
    assert receipt["outcome"] == "finished", receipt
    home = fleet.poll(a_dir, job_id)
    assert home["outcome"] == "finished"
    jp = os.path.join(b_dir, "dispatched-fleet-job-1", "journal.jsonl")
    recs = [json.loads(l) for l in open(jp) if l.strip()]
    verify_chain(recs)
    print(f"BEAT 3  dispatch:   alpha sent {job_id}; beta executed it "
          "under its own monitor; the receipt came home "
          f"({home['remote_run_id']}, outcome {home['outcome']})")

    # BEAT 4 — one story: both nodes' journals, one timeline
    merged = fleet.merge()
    assert merged["broken"] == []
    finished = [e for e in merged["events"]
                if e["type"] == "run.finished"]
    print(f"BEAT 4  one story:  {len(merged['events'])} events from "
          f"{len(merged['nodes'])} nodes, interleaved by time, every "
          f"chain verified in place; {len(finished)} run(s) finished, "
          "each traceable to its node:")
    for e in finished:
        print(f"    [{e['node']}] {e['payload'].get('run_id', '?')}: "
              f"\"{e['payload'].get('answer', '')[:48]}\"")

    verify_chain(mgr_a.sysj.records)
    verify_chain(mgr_b.sysj.records)
    print("chains OK: both nodes verified independently — the merge "
          "never rewrote a chain")
    print("FLEET DEMO: PASS")


if __name__ == "__main__":
    main()
