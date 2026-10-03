#!/usr/bin/env python3
"""M27 demo: the readable OS — the five-moment story, told entirely in
plain-language sentences drawn from real journal records.

BEAT 1  hired:        a run does its job; its story is its own logbook
BEAT 2  locked door:  it wants the internet; the OS refuses, on the record
BEAT 3  the manager:  it stops and asks; a human answers; it proceeds
BEAT 4  the outage:   everything goes away mid-task; the logbook resumes it
BEAT 5  the report:   the whole project, as a digest a non-technical
                      stakeholder can audit — plus the trust receipt
Run: .venv/bin/python demo/story_demo.py [--handout]
"""
import json
import os
import shutil
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from test_m24_operator import run_cli  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
CURL = {"kind": "run_command", "argv": ["curl", "https://x.example"]}
STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "greeting.txt", "content": "hello"}},
    {"kind": "intent", "intent": CURL},
    {"kind": "final", "answer": "the greeting is ready"}]


def tell(records, run_id, only=None):
    from story import render_story
    lines = render_story(records, run_id)
    for line in lines:
        if only is None or only.lower() in line.lower():
            print(f"    {line}")
    return lines


def main():
    handout = "--handout" in sys.argv
    root = os.path.join(REPO, "runs", "story-demo")
    shutil.rmtree(root, ignore_errors=True)
    args = ["--json", "--root", root]
    run_cli(*args, "init")

    print("BEAT 1  hired — a worker with a badge and a job")
    steps_file = os.path.join(root, "steps.json")
    with open(steps_file, "w") as f:
        json.dump(STEPS, f)
    run_cli(*args, "run", "submit", "--goal", "prepare a greeting",
            "--run-id", "worker", "--steps-file", steps_file)
    tell(*_records("worker"))

    print("\nBEAT 2  the locked door — it wants the internet; the OS "
          "says no, forever")
    print("    (the refusal above is a permanent line in the logbook)")

    print("\nBEAT 3  the manager — it stops and asks before something "
          "risky")
    asky = [{"kind": "intent", "intent": {
        "kind": "run_command", "argv": ["publish", "--production"]}},
        {"kind": "final", "answer": "published"}]
    with open(steps_file, "w") as f:
        json.dump(asky, f)
    run_cli(*args, "run", "submit", "--goal", "ship the release",
            "--run-id", "shipper", "--ask-on", "run_command",
            "--steps-file", steps_file)
    code, payload = run_cli(*args, "approvals", "list")
    ask_file = next(a["file"] for a in payload["approvals"]
                    if not a["decided"])
    print(f"    the OS posted the request: {ask_file}")
    print("    a human reads it and answers from the terminal:")
    code, _ = run_cli(*args, "approvals", "decide", ask_file, "--approve")
    assert code == 0
    from harness_cli import _completed  # noqa: F401 — noqa for clarity
    mgr = RunManager(os.path.join(root, "runs"), max_workers=1)
    with open(steps_file) as f:
        resume_steps = json.load(f)
    mgr.submit(RunSpec(goal="ship the release", run_id="shipper",
                       capabilities={"ask_on": {"intents":
                                                ["run_command"]}},
                       steps=resume_steps, clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    tell(*_records("shipper"))

    print("\nBEAT 4  the outage — the lights go out mid-task")
    park_spec = RunSpec(goal="overnight ingest", run_id="outage",
                        capabilities={"allow_commands": []},
                        steps=[{"kind": "intent", "intent": {
                            "kind": "run.wait", "event": "power-back"}},
                            {"kind": "final",
                             "answer": "picked up where I left off"}],
                        clock=LogicalClock(BASE_MS))
    mgr.submit(park_spec)
    mgr.run_all()
    print("    everything stops. the logbook remembers.")
    del mgr
    mgr2 = RunManager(os.path.join(root, "runs"), max_workers=1)
    mgr2.resume_event("power-back")  # journaled spec: no caller input
    mgr2.run_all()
    tell(*_records("outage"))

    print("\nBEAT 5  the report — the whole story, auditable")
    code, report = run_cli(*args, "report")
    assert code == 0
    print(f"    runs finished: {report['runs']['finished']}; "
          f"refusals recorded: {len(report['refusals'])}; "
          f"human approvals: {report['approvals']}")
    print(f"    seal: {report['seal']}")
    code, receipt = run_cli(*args, "receipt", "worker")
    print()
    for line in receipt["text"]:
        print(f"  {line}")

    verify_chain(mgr2.sysj.records)
    print("\nchains OK: system journal verified")
    if handout:
        out = os.path.join(root, "TRUST-RECEIPT.md")
        with open(out, "w") as f:
            f.write("# harnessOS — Trust Receipt\n\n")
            f.write("Every line below is drawn from a tamper-evident "
                    "ledger, not a narrative.\n\n")
            for run_id in ("worker", "shipper", "outage"):
                code, r = run_cli(*args, "receipt", run_id)
                f.write(f"## {run_id}\n\n```\n")
                f.write("\n".join(r["text"]) + "\n```\n\n")
            code, report = run_cli(*args, "report")
            f.write("## Project report\n\n"
                    f"- runs finished: {report['runs']['finished']}\n"
                    f"- refusals recorded: {len(report['refusals'])}\n"
                    f"- human approvals: {report['approvals']}\n"
                    f"- spend: ${report['cost_usd']:.4f}\n"
                    f"- seal: {report['seal']}\n")
        print(f"handout written: {out}")
    print("STORY DEMO: PASS")


def _records(run_id):
    jp = os.path.join(REPO, "runs", "story-demo", "runs", run_id,
                      "journal.jsonl")
    with open(jp) as f:
        return [json.loads(l) for l in f if l.strip()], run_id


if __name__ == "__main__":
    main()
