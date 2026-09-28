#!/usr/bin/env python3
"""Generic run worker: submits one agent RunSpec from a JSON spec file and
runs it to completion (resume-capable). Used by the chaos matrix and demos.

Usage: python3 demo/run_worker.py <spec_json> <runs_dir>
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from scheduler import RunManager, RunSpec  # noqa: E402
from ledger import LogicalClock  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("spec_json")
    parser.add_argument("runs_dir")
    args = parser.parse_args()

    with open(args.spec_json) as f:
        spec = json.load(f)

    mgr = RunManager(args.runs_dir, max_workers=1)
    mgr.submit(RunSpec(goal=spec["goal"], run_id=spec["run_id"],
                       capabilities=spec.get("capabilities", {}),
                       model=None, steps=spec["steps"],
                       clock=LogicalClock(BASE_MS)))
    outcomes = mgr.run_all()
    print(json.dumps({"run_id": spec["run_id"],
                      "outcome": outcomes.get(spec["run_id"])}))


if __name__ == "__main__":
    main()
