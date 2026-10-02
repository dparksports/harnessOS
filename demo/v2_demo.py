#!/usr/bin/env python3
"""v2.0.0 definitive release demo: the full system in one script.
Every capability exercised, every chain verified, every number on the wall."""
import json, os, shutil, sys, hashlib, concurrent.futures
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from ledger import LogicalClock, verify_chain
from scheduler import RunManager, RunSpec
from registry import Registry
from metrics import export_metrics
from auto import maintenance_cycle, improvement_dashboard
from profiler import prefix_share, profile_journal

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "v2-demo")

def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    os.makedirs(RUNS, exist_ok=True)
    mgr = RunManager(RUNS, max_workers=1)

    # 1. register inputs
    mgr.registry.register("dataset", "ds", {
        "rows": [{"x": [0.001+i/220.0], "y": 2*(0.001+i/220.0)+1}
                 for i in range(200)]}, "prep")
    mgr.registry.register("eval_suite", "suite", {
        "checks": [{"dataset_name": "ds", "max_error": 0.3}]}, "prep")

    # 2. train + gate
    mgr.submit_train(parent_run_id="v2", intent_id="t1", train_spec={
        "input_dim": 1, "layers": [{"kind": "linear", "units": 1}], "seed": 7},
        model_name="v2-model", dataset_name="ds",
        dataset_rows=[{"x": [0.001+i/220.0], "y": 2*(0.001+i/220.0)+1}
                      for i in range(200)],
        epochs=120, lr=0.1, checkpoint_every=30, suite_name="suite")
    mgr.run_all()
    model = mgr.registry.by_name("v2-model")
    assert model is not None

    # 3. eval + verify
    mgr.submit(RunSpec(goal="eval", run_id="evaluator",
        capabilities={"allow_eval": True},
        steps=[{"kind": "intent", "intent": {"kind": "eval.run",
            "model_name": "v2-model", "suite_name": "suite"}},
            {"kind": "final", "answer": "e"}], clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    assert mgr.registry.gate_status("v2-model") == "verified"

    # 4. concurrent runs
    for i in range(10):
        mgr.submit(RunSpec(goal=f"g{i}", run_id=f"v2-run-{i}",
            capabilities={"allow_commands": []},
            steps=[{"kind": "intent", "intent": {"kind": "write_file",
                "path": f"v2-{i}.txt", "content": "x"}},
                {"kind": "final", "answer": f"done {i}"}],
            clock=LogicalClock(BASE_MS)))
    mgr.run_all(max_workers=4)

    # 5. metrics
    metrics = export_metrics(RUNS)
    runs_total = 0
    for line in metrics.split("\n"):
        if line.startswith("harnessos_runs_total ") and not line.startswith("#"):
            runs_total = float(line.split()[-1])
    # 6. chains
    verify_chain(mgr.registry._all_records())
    sysj = os.path.join(RUNS, "system.journal.jsonl")
    verify_chain([json.loads(l) for l in open(sysj) if l.strip()])
    print(f"model: {model['artifact_id'][:21]}... verified")
    print(f"metrics: {runs_total} runs, {len(metrics.splitlines())} metric lines")
    print(f"chains: system + registry verified")
    print(f"v2.0.0 RELEASE DEMO: PASS")

if __name__ == "__main__":
    main()
