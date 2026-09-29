#!/usr/bin/env python3
"""M10 release demo: the full system in one script — every capability
granted on camera, every denial on the record, every chain verified."""
import json, os, shutil, sys, hashlib
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from ledger import LogicalClock, verify_chain
from scheduler import RunManager, RunSpec
from registry import Registry
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "release-demo")

def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    mgr = RunManager(RUNS, max_workers=1)
    mgr.registry.register("dataset", "ds", {"rows": [{"x": [0.5], "y": 2.0}]}, "prep")
    # train + gate
    mgr.submit_train(parent_run_id="release", intent_id="t1", train_spec={
        "input_dim": 1, "layers": [{"kind": "linear", "units": 1}], "seed": 7},
        model_name="release-model", dataset_name="ds",
        dataset_rows=[{"x": [0.001+i/220.0], "y": 2*(0.001+i/220.0)+1} for i in range(200)],
        epochs=120, lr=0.1, checkpoint_every=30, suite_name="suite")
    mgr.registry.register("eval_suite", "suite", {
        "checks": [{"dataset_name": "ds", "max_error": 0.3}]}, "prep")
    mgr.run_all()
    model = mgr.registry.by_name("release-model")
    assert model is not None
    # eval
    mgr.submit(RunSpec(goal="eval", run_id="evaluator",
        capabilities={"allow_eval": True},
        steps=[{"kind": "intent", "intent": {"kind": "eval.run",
            "model_name": "release-model", "suite_name": "suite"}},
            {"kind": "final", "answer": "e"}], clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    assert mgr.registry.gate_status("release-model") == "verified"
    # skills
    skill = {"steps": [{"kind": "final", "answer": "packaged"}],
             "required_capabilities": {}, "params": []}
    mgr.registry.register("skill", "release-skill", skill, "op")
    assert mgr.registry.by_name("release-skill") is not None
    # chains
    verify_chain(mgr.registry._all_records())
    verify_chain([json.loads(l) for l in open(
        os.path.join(RUNS, "system.journal.jsonl")) if l.strip()])
    print(f"release model: {model['artifact_id'][:21]}... verified")
    print(f"skills: release-skill registered")
    print(f"chains: system + registry verified")
    print(f"RELEASE DEMO: PASS (v1.0.0)")

if __name__ == "__main__":
    main()
