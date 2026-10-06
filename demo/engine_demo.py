#!/usr/bin/env python3
"""M39 demo: the conditional engine — manifests that branch and fan out.

BEAT 1  taken:      the `when` branch runs for verbose mode
BEAT 2  skipped:    the same manifest, quiet mode — the branch is
                    skipped, and the journaled plan says why
BEAT 3  fan-out:    one foreach step deploys to three hosts in order
Run: .venv/bin/python demo/engine_demo.py
"""
import json
import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager  # noqa: E402
from test_m24_operator import run_cli  # noqa: E402

MANIFEST = {
    "name": "publisher", "version": "1.0",
    "inputs": ["topic", "mode", "hosts"],
    "steps": [
        {"name": "always", "kind": "intents", "intents": [
            {"kind": "write_file", "path": "base-{{topic}}.txt",
             "content": "base"}]},
        {"name": "verbose", "kind": "intents",
         "when": {"param": "mode", "equals": "verbose"},
         "intents": [
             {"kind": "write_file", "path": "verbose-{{topic}}.txt",
              "content": "details"}]},
        {"name": "fanout", "kind": "intents",
         "foreach": "hosts", "as": "host",
         "intents": [
             {"kind": "write_file", "path": "node-{{host}}.txt",
              "content": "deployed to {{host}}"}]}],
    "capabilities_required": {}, "outputs": []}


def main():
    root = os.path.join(REPO, "runs", "engine-demo")
    shutil.rmtree(root, ignore_errors=True)
    args = ["--json", "--root", root]
    run_cli(*args, "init")
    mgr = RunManager(os.path.join(root, "runs"), max_workers=1)
    mgr.registry.register("workflow", "publisher", MANIFEST, "prep")

    def show(run_id):
        recs = [json.loads(l) for l in open(
            os.path.join(root, "runs", run_id, "journal.jsonl"))
            if l.strip()]
        paths = [r["payload"]["receipt"]["path"] for r in recs
                 if r["type"] == "effect.executed"]
        plan = next((r for r in mgr.sysj.records
                     if r["type"] == "workflow.plan"
                     and r["payload"]["run_id"] == run_id), None)
        return paths, plan

    run_id = mgr.run_workflow("publisher",
                              {"topic": "report", "mode": "verbose",
                               "hosts": []},
                              parent_run_id="beat-1")
    mgr.run_all()
    paths, plan = show(run_id)
    assert "base-report.txt" in paths and "verbose-report.txt" in paths
    print(f"BEAT 1  taken:    {paths}")
    plan_rows = [(s["name"], s["included"])
                 for s in plan["payload"]["plan"]]
    print(f"          plan:   {plan_rows}")

    run_id = mgr.run_workflow("publisher",
                              {"topic": "report", "mode": "quiet",
                               "hosts": []},
                              parent_run_id="beat-2")
    mgr.run_all()
    paths, plan = show(run_id)
    assert "verbose-report.txt" not in paths
    print(f"BEAT 2  skipped:  {paths}")
    plan_rows = [(s["name"], s["included"])
                 for s in plan["payload"]["plan"]]
    print(f"          plan:   {plan_rows}")

    run_id = mgr.run_workflow("publisher",
                              {"topic": "report", "mode": "quiet",
                               "hosts": ["alpha", "beta", "gamma"]},
                              parent_run_id="beat-3")
    mgr.run_all()
    paths, plan = show(run_id)
    assert paths == ["base-report.txt", "node-alpha.txt",
                     "node-beta.txt", "node-gamma.txt"]
    fanout = next(s for s in plan["payload"]["plan"]
                  if s["name"] == "fanout")
    print(f"BEAT 3  fan-out:  {paths}")
    print(f"          plan:   fanout expanded for "
          f"{fanout['expanded_for']}")

    verify_chain(mgr.sysj.records)
    print("chains OK: plans and effects journaled")
    print("ENGINE DEMO: PASS")
    shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
