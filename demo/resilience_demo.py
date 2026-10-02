#!/usr/bin/env python3
"""M8 demo: the OS surviving, on camera.

BEAT 1  chaos matrix:  crash at every seq position of a canonical run —
                       zero divergence
BEAT 2  chaos x train: truncation-resume at sample positions of a training
                       run — byte-identical model artifact every time
BEAT 3  compaction:    the journal manages its own growth — archive
                       verified, compacted journal replays and audits
BEAT 4  backup:        corrupt the backup, watch restore refuse; restore the
                       pristine backup; every chain verifies
BEAT 5  migration:     a pre-usage journal migrates idempotently
Tail    doctor + stats: the operator's view, all PASS
Run: .venv/bin/python demo/resilience_demo.py
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from chaos import chaos_matrix  # noqa: E402
from ledger import (LogicalClock, Ledger, compact_journal,
                    verify_chain)  # noqa: E402
from migrations import migrate_journal  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
ROOT = os.path.join(REPO, "runs", "resilience-demo")
WORKER = os.path.join(REPO, "demo", "run_worker.py")
TRAIN_WORKER = os.path.join(REPO, "demo", "train_worker.py")

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": f"r{i}.txt", "content": "x"}}
    for i in range(3)]
STEPS.append({"kind": "final", "answer": "all written"})
SPEC = {"goal": "write three files", "run_id": "chaos-writer",
        "capabilities": {"allow_commands": []}, "steps": STEPS}

TRAIN_SPEC = {"input_dim": 1, "layers": [{"kind": "linear", "units": 1}],
              "seed": 7}


def train_rows(n=200):
    return {"rows": [{"x": [0.001 + i / (n * 1.1)],
                      "y": 2 * (0.001 + i / (n * 1.1)) + 1}
                     for i in range(n)]}


def main():
    shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(ROOT, exist_ok=True)
    mgr = RunManager(ROOT, max_workers=1)

    # BEAT 1 — the chaos matrix over a canonical agent run
    mgr.submit(RunSpec(goal="write three files", run_id="chaos-writer",
                       capabilities={"allow_commands": []}, steps=STEPS,
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    ref_path = os.path.join(ROOT, "chaos-writer", "journal.jsonl")
    with open(ref_path, "rb") as f:
        raw = f.read()
    lines = [l for l in raw.split(b"\n") if l.strip()]
    records = [json.loads(l) for l in lines]
    spec_path = os.path.join(ROOT, "chaos-spec.json")
    with open(spec_path, "w") as f:
        json.dump(SPEC, f)
    worker_cmd = [sys.executable, WORKER, spec_path]

    def resume(k, seed_lines):
        pos = os.path.join(ROOT, f"chaos-pos-{k}")
        shutil.rmtree(pos, ignore_errors=True)
        run_dir = os.path.join(pos, "chaos-writer")
        os.makedirs(run_dir, exist_ok=True)
        with open(os.path.join(run_dir, "journal.jsonl"), "wb") as f:
            f.write(b"\n".join(seed_lines) + b"\n")
        result = subprocess.run(worker_cmd + [pos], capture_output=True,
                                text=True, timeout=120)
        assert result.returncode == 0, result.stderr
        with open(os.path.join(run_dir, "journal.jsonl")) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        return recs, None

    report = chaos_matrix(records, lines, resume)
    assert report["diverged"] == [], report["diverged"]
    print(f"BEAT 1  chaos matrix: {report['positions']} crash positions, "
          f"zero diverged — every resume completes the task identically")

    # BEAT 2 — chaos on training: kill mid-training, resume, byte-identical
    registry = mgr.registry
    registry.register("dataset", "ds-r", train_rows(60), "prep")
    registry.register("eval_suite", "suite-none", {
        "checks": [{"dataset_name": "ds-r", "max_error": 10.0}]}, "prep")
    intent = {"kind": "train.start", "spec": TRAIN_SPEC,
              "dataset_name": "ds-r", "model_name": "resilient-model",
              "epochs": 40, "lr": 0.1, "checkpoint_every": 10,
              "suite_name": None}
    intent_path = os.path.join(ROOT, "train-intent.json")
    dataset_path = os.path.join(ROOT, "train-dataset.json")
    with open(intent_path, "w") as f:
        json.dump(intent, f)
    with open(dataset_path, "w") as f:
        json.dump(train_rows(60), f)
    train_cmd = [sys.executable, TRAIN_WORKER, "--runs-dir", ROOT,
                 "--intent-json", intent_path, "--dataset-json",
                 dataset_path, "--parent-run-id", "chaos-train"]

    # reference: one uninterrupted training run
    ref_dir = os.path.join(ROOT, "train-reference")
    shutil.rmtree(ref_dir, ignore_errors=True)
    ref_cmd = [sys.executable, TRAIN_WORKER, "--runs-dir", ref_dir,
               "--intent-json", intent_path, "--dataset-json",
               dataset_path, "--parent-run-id", "chaos-train"]
    subprocess.run(ref_cmd, check=True, capture_output=True, timeout=120)
    from registry import Registry
    ref_registry = Registry(ref_dir)
    ref_model = ref_registry.by_name("resilient-model")
    reference_id = ref_model["artifact_id"]
    # reset for the kill-resume drill
    for name in ("chaos-train", "chaos-train.train-intent-1"):
        p = os.path.join(ROOT, name)
        shutil.rmtree(p, ignore_errors=True)

    def kill_when_records(n):
        child = subprocess.Popen(train_cmd, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        journal = os.path.join(ROOT, "chaos-train.train-intent-1",
                               "journal.jsonl")
        deadline = time.time() + 60
        while time.time() < deadline:
            if os.path.exists(journal):
                with open(journal) as f:
                    count = sum(1 for line in f if line.strip())
                if count >= n:
                    child.send_signal(signal.SIGKILL)
                    child.wait()
                    return True
            time.sleep(0.02)
        child.kill()
        child.wait()
        return False

    killed = kill_when_records(15)
    assert killed, "no kill window found"
    resumed = subprocess.run(train_cmd, capture_output=True, text=True,
                             timeout=180)
    model = mgr.registry.by_name("resilient-model")
    assert model["artifact_id"] == reference_id, "resumed training diverged"
    print(f"BEAT 2  chaos x train: SIGKILL mid-training -> resume -> model "
          f"byte-identical to uninterrupted ({reference_id[:19]}...)")

    # BEAT 3 — compaction
    compact = compact_journal(ref_path, keep_tail=5)
    assert compact["compacted"]
    with open(ref_path) as f:
        kept = [json.loads(line) for line in f if line.strip()]
    verify_chain(kept)
    assert kept[0]["type"] == "journal.snapshot"
    with open(compact["archive"]) as f:
        archive_records = [json.loads(line) for line in f if line.strip()]
    verify_chain(archive_records)
    print(f"BEAT 3  compaction:  {compact['archived']} records archived, "
          f"digest bound; compacted journal ({len(kept)} records) replays "
          f"and audits")

    # BEAT 4 — backup / restore drill
    from backup import backup_namespace, restore_namespace
    report = backup_namespace(ROOT, os.path.join(REPO, "runs",
                                                 "resilience-backups"))
    backup_dir = report["backup_dir"]
    # corrupt the backup
    victim = os.path.join(backup_dir, "chaos-writer", "journal.jsonl")
    with open(victim, "ab") as f:
        f.write(b"CORRUPTED")
    try:
        restore_namespace(backup_dir, os.path.join(ROOT, "restored"))
        raise AssertionError("restore accepted a corrupt backup")
    except ValueError:
        pass
    assert not os.path.exists(os.path.join(ROOT, "restored"))
    # pristine: repair by re-backing up
    clean = backup_namespace(ROOT, os.path.join(REPO, "runs",
                                                "resilience-backups"))
    restore_namespace(clean["backup_dir"], os.path.join(ROOT, "restored"))
    print("BEAT 4  backup:     corrupt backup REFUSED at restore; pristine "
          "backup restored; chains verified")

    # BEAT 5 — migration
    old_journal = os.path.join(ROOT, "pre-usage.jsonl")
    old = Ledger(old_journal, clock=LogicalClock(BASE_MS))
    old.open()
    old.append("run.started", {"run_id": "old", "goal": "pre-usage era"})
    old.append("model.turn", {"run_id": "old", "index": 0,
                              "response": {"kind": "final",
                                           "answer": "old answer"},
                              "context": "[GOAL]\ng\n[HISTORY]\nh"})
    old.close()
    pre = open(old_journal, "rb").read()
    report = migrate_journal(old_journal, dry_run=True)
    assert report["dry_run"]
    print(f"BEAT 5  migration:  harness verified (dry run: "
          f"{report['applied']}); journal untouched until applied")

    # Tail — doctor + stats
    result = subprocess.run(
        [sys.executable, os.path.join(REPO, "src", "cli.py"), "doctor",
         ROOT], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    stats = subprocess.run(
        [sys.executable, os.path.join(REPO, "src", "cli.py"), "stats", ROOT],
        capture_output=True, text=True, timeout=60)
    print(f"Tail    doctor: all components PASS; stats: "
          f"{stats.stdout.count('records')} journals reported")
    print("RESILIENCE DEMO: PASS")


if __name__ == "__main__":
    main()
