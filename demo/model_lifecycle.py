#!/usr/bin/env python3
"""M3 demo: the full model lifecycle, governed end to end.

BEAT 1  design:   over-budget spec rejected by the dry-run compiler
BEAT 2  train:    kill -9 mid-training -> resume -> byte-identical model,
                  eval gate flips it to verified
BEAT 3  extend:   adapter on new data, regression gate holds, parent immutable
BEAT 4  compose:  a router dispatches inputs across two verified bases
Run: .venv/bin/python demo/model_lifecycle.py
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from profiler import profile_journal  # noqa: E402
from registry import Registry  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
# the demo's own project directory, emptied with it. It used to run in
# the repository's shared runs/ and to clean only some of what it left:
# from the second run on, a finished worker journal was still there, so
# the "kill mid-training" beat cut nothing, the worker trained under a
# suffixed id, and the run it reported on was the stale one.
RUNS = tempfile.mkdtemp(prefix="harnessos-model-lifecycle-")
WORKER = os.path.join(REPO, "demo", "train_worker.py")
SPEC = {"input_dim": 1, "layers": [{"kind": "linear", "units": 1}], "seed": 7}
OVER_BUDGET_SPEC = {"input_dim": 1,
                    "layers": [{"kind": "linear", "units": 64},
                               {"kind": "linear", "units": 1}], "seed": 7}


def rows_for(fn, lo, hi, n=200):
    return {"rows": [{"x": [lo + (hi - lo) * i / n],
                      "y": fn(lo + (hi - lo) * i / n)} for i in range(n)]}


def run_agent(mgr, run_id, capabilities, steps):
    mgr.submit(RunSpec(goal="model lifecycle", run_id=run_id,
                       capabilities=capabilities, steps=steps,
                       clock=LogicalClock(BASE_MS)))


def journal_records(run_id):
    path = os.path.join(RUNS, run_id, "journal.jsonl")
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def wait_for_checkpoint(train_run_id):
    path = os.path.join(RUNS, train_run_id, "journal.jsonl")
    deadline = time.time() + 60
    while time.time() < deadline:
        if os.path.exists(path) and '"train.checkpoint"' in open(path).read():
            return True
        time.sleep(0.02)
    return False


def main():
    try:
        _run()
    finally:
        shutil.rmtree(RUNS, ignore_errors=True)


def _run():
    registry = Registry(RUNS)
    registry.register("dataset", "ds-ml-base",
                      rows_for(lambda x: 2 * x + 1, 0.0, 1.0), "prep")
    registry.register("dataset", "ds-ml-extra",
                      rows_for(lambda x: 2 * x + 1, 0.9, 1.2), "prep")
    registry.register("dataset", "ds-ml-b",
                      rows_for(lambda x: -x + 5, 10.0, 11.0), "prep")
    registry.register("eval_suite", "suite-ml-base", {
        "checks": [{"dataset_name": "ds-ml-base", "max_error": 0.25}]},
        "prep")
    registry.register("eval_suite", "suite-ml-adapter", {
        "checks": [{"dataset_name": "ds-ml-base", "max_error": 0.4},
                   {"dataset_name": "ds-ml-extra", "max_error": 0.4}]},
        "prep")
    registry.register("eval_suite", "suite-ml-b", {
        "checks": [{"dataset_name": "ds-ml-b", "max_error": 0.4}]}, "prep")

    # BEAT 1 — the dry-run compiler rejects an over-budget design
    mgr = RunManager(RUNS, max_workers=1)
    run_agent(mgr, "model-lifecycle-designer",
              {"allow_train": True, "allow_datasets": ["ds-ml-base"],
               "max_train_params": 10},
              [{"kind": "intent", "intent": {
                  "kind": "train.start", "spec": OVER_BUDGET_SPEC,
                  "dataset_name": "ds-ml-base", "model_name": "too-big",
                  "epochs": 10}},
               {"kind": "final", "answer": "designer done"}])
    outcomes = mgr.run_all()
    denial = next(r for r in mgr.sysj.records if r["type"] == "sched.completed"
                  and r["payload"]["run_id"] == "model-lifecycle-designer")
    train_journal = os.path.join(RUNS, "designer.train-intent-1",
                                 "journal.jsonl")
    print("BEAT 1  design:    over-budget spec denied at admission "
          f"({outcomes['model-lifecycle-designer']}) — no training run: "
          f"{not os.path.exists(train_journal)}")

    # BEAT 2 — train base A with a real SIGKILL, resume, verify
    intent = {"kind": "train.start", "spec": SPEC, "dataset_name": "ds-ml-base",
              "model_name": "base-ml-a", "epochs": 120, "lr": 0.1,
              "checkpoint_every": 30, "suite_name": "suite-ml-base"}
    intent_path = os.path.join(RUNS, "ml-worker-intent.json")
    dataset_path = os.path.join(RUNS, "ml-worker-dataset.json")
    with open(intent_path, "w") as f:
        json.dump(intent, f)
    with open(dataset_path, "w") as f:
        json.dump(rows_for(lambda x: 2 * x + 1, 0.0, 1.0), f)
    cmd = [sys.executable, WORKER, "--runs-dir", RUNS,
           "--intent-json", intent_path, "--dataset-json", dataset_path,
           "--parent-run-id", "base-a-worker", "--slow-epoch-ms", "25"]
    train_run_id = "base-a-worker.train-intent-1"
    child = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    assert wait_for_checkpoint(train_run_id), "no checkpoint before kill"
    child.send_signal(signal.SIGKILL)
    child.wait()
    resumed = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=120)
    outcome = json.loads(resumed.stdout.strip().splitlines()[-1])
    assert outcome["outcome"] == "finished", outcome
    # the run that resumed is the run that was cut: a fresh journal id
    # here would mean the beat trained from scratch and proved nothing
    assert outcome["run_id"] == train_run_id, (outcome, train_run_id)

    mgr2 = RunManager(RUNS, max_workers=1)
    mgr2.submit_train(parent_run_id="supervisor", intent_id="ref",
                      train_spec=SPEC, model_name="base-ml-a-ref",
                      dataset_name="ds-ml-base",
                      dataset_rows=rows_for(lambda x: 2 * x + 1,
                                            0.0, 1.0)["rows"],
                      epochs=120, lr=0.1, checkpoint_every=30,
                      suite_name="suite-ml-base")
    mgr2.run_all()
    killed_model = registry.by_name("base-ml-a")
    ref_model = registry.by_name("base-ml-a-ref")
    assert killed_model["artifact_id"] == ref_model["artifact_id"], \
        "resumed training diverged from the uninterrupted run"

    run_agent(mgr2, "model-lifecycle-evaluator", {"allow_eval": True},
              [{"kind": "intent", "intent": {
                  "kind": "eval.run", "model_name": "base-ml-a",
                  "suite_name": "suite-ml-base"}},
               {"kind": "final", "answer": "e"}])
    mgr2.run_all()
    assert registry.gate_status("base-ml-a") == "verified"
    print(f"BEAT 2  train:    SIGKILL mid-training -> resume -> model "
          f"byte-identical to uninterrupted run "
          f"({killed_model['artifact_id'][:19]}...) -> gate VERIFIED")

    # BEAT 3 — incremental adapter under the regression gate
    run_agent(mgr2, "model-lifecycle-extender",
              {"allow_train": True, "allow_datasets": ["ds-ml-extra"],
               "max_train_params": 10},
              [{"kind": "intent", "intent": {
                  "kind": "train.finetune", "parent_name": "base-ml-a",
                  "dataset_name": "ds-ml-extra", "adapter_name": "adapter-ml",
                  "suite_name": "suite-ml-adapter", "epochs": 120, "lr": 0.1,
                  "checkpoint_every": 30}},
               {"kind": "final", "answer": "e"}])
    mgr2.run_all()
    parent_bytes_before = open(registry._store_path(
        registry.by_name("base-ml-a")["artifact_id"]), "rb").read()
    run_agent(mgr2, "model-lifecycle-evaluator-2", {"allow_eval": True},
              [{"kind": "intent", "intent": {
                  "kind": "eval.run", "model_name": "adapter-ml",
                  "suite_name": "suite-ml-adapter"}},
               {"kind": "final", "answer": "e"}])
    mgr2.run_all()
    parent_bytes_after = open(registry._store_path(
        registry.by_name("base-ml-a")["artifact_id"]), "rb").read()
    assert parent_bytes_before == parent_bytes_after, "parent mutated!"
    assert registry.gate_status("adapter-ml") == "verified"
    print("BEAT 3  extend:   adapter trained on new data; regression gate "
          "held; parent artifact immutable")

    # BEAT 4 — incorporate a second base and route across both
    mgr3 = RunManager(RUNS, max_workers=1)
    mgr3.submit_train(parent_run_id="supervisor", intent_id="b",
                      train_spec=SPEC, model_name="base-ml-b",
                      dataset_name="ds-ml-b",
                      dataset_rows=rows_for(lambda x: -x + 5,
                                            10.0, 11.0)["rows"],
                      epochs=150, lr=0.1, checkpoint_every=50,
                      suite_name="suite-ml-b")
    mgr3.run_all()
    run_agent(mgr3, "model-lifecycle-router", {"allow_eval": True},
              [{"kind": "intent", "intent": {
                  "kind": "eval.run", "model_name": "base-ml-b",
                  "suite_name": "suite-ml-b"}},
               {"kind": "final", "answer": "e"}])
    mgr3.run_all()
    registry.register("router", "router-ml", {
        "rules": [{"if_x_max": 5.0, "model_name": "adapter-ml"}],
        "default": "base-ml-b"}, "prep")

    route_results = []
    for x in (0.5, 10.5):
        mgr4 = RunManager(RUNS, max_workers=1)
        run_agent(mgr4, f"model-lifecycle-router-{x}",
                  {"allow_routers": ["router-ml"]},
                  [{"kind": "intent", "intent": {
                      "kind": "model.route", "router_name": "router-ml",
                      "x": x}},
                   {"kind": "final", "answer": "r"}])
        mgr4.run_all()
        receipt = next(r for r in journal_records(
            f"model-lifecycle-router-{x}")
            if r["type"] == "effect.executed")["payload"]["receipt"]
        route_results.append(receipt)
    assert route_results[0]["routed_to"] == "adapter-ml"
    assert route_results[1]["routed_to"] == "base-ml-b"
    print(f"BEAT 4  compose:  x=0.5 routed to {route_results[0]['routed_to']} "
          f"(y={route_results[0]['y']:.2f}); x=10.5 routed to "
          f"{route_results[1]['routed_to']} (y={route_results[1]['y']:.2f})")

    verify_chain(registry._all_records())
    verify_chain([json.loads(line)
                  for line in open(os.path.join(RUNS,
                                                "system.journal.jsonl"))
                  if line.strip()])
    train_records = journal_records(train_run_id)
    report = profile_journal(train_records)
    was_resumed = any(r["type"] == "run.resumed" for r in train_records)
    assert was_resumed, "the training run did not resume: nothing was cut"
    print(f"chains OK: registry + system journal verified; "
          f"train-run epochs journaled: "
          f"{sum(1 for r in train_records if r['type'] == 'train.epoch')}, "
          f"resumed: {was_resumed}")
    print("MODEL LIFECYCLE DEMO: PASS")


if __name__ == "__main__":
    main()
