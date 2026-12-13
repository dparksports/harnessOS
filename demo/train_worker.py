#!/usr/bin/env python3
"""Train worker: submits one train job (deterministic id) and runs it to
completion or resume. Used by tests and demos for the kill -9 resume proof.
"""

import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from scheduler import RunManager  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs-dir", required=True)
    parser.add_argument("--intent-json", required=True)
    parser.add_argument("--dataset-json", required=True)
    parser.add_argument("--parent-run-id", default="supervisor")
    parser.add_argument("--slow-epoch-ms", type=int, default=0)
    args = parser.parse_args()

    with open(args.intent_json) as f:
        intent = json.load(f)
    with open(args.dataset_json) as f:
        dataset_rows = json.load(f)["rows"]

    manager = RunManager(args.runs_dir, max_workers=1)
    run_id = manager.submit_train(
        parent_run_id=args.parent_run_id,
        intent_id="intent-1",
        train_spec=intent["spec"],
        model_name=intent["model_name"],
        dataset_name=intent["dataset_name"],
        dataset_rows=dataset_rows,
        epochs=int(intent["epochs"]),
        lr=float(intent.get("lr", 0.05)),
        checkpoint_every=int(intent.get("checkpoint_every", 10)),
        # the gate travels with the job: a model trained without its
        # suite is registered with no gate and can never be "verified"
        suite_name=intent.get("suite_name"),
        slow_epoch_ms=args.slow_epoch_ms)
    outcomes = manager.run_all()
    manager.close()
    print(json.dumps({"run_id": run_id, "outcome": outcomes.get(run_id)}))


if __name__ == "__main__":
    main()
