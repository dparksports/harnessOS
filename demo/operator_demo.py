#!/usr/bin/env python3
"""M24 demo: the operator console — a full day-1 workflow driven entirely
through the `harness` CLI, asserting on --json output and exit codes.

BEAT 1  onboard:    harness init scaffolds the project
BEAT 2  operate:    run submit / status / list through the CLI
BEAT 3  govern:     the approval queue answered from the terminal
BEAT 4  observe:    journal verify/tail, doctor, metrics, dashboard
BEAT 5  schedule:   schedule add/ls + a watch tick fires it
BEAT 6  durabable:  backup, corrupt the journal, restore, verify green
Run: .venv/bin/python demo/operator_demo.py
"""
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402
from harness_cli import EXIT_OK, EXIT_USAGE, EXIT_FAILURE  # noqa: E402


def check(code, expected, label):
    assert code == expected, f"{label}: exit {code} != {expected}"


def main():
    tmp = tempfile.TemporaryDirectory()
    root = os.path.join(tmp.name, "project")
    args = ["--json", "--root", root]

    # BEAT 1 — onboard: init scaffolds everything an operator needs
    code, payload = run_cli(*args, "init")
    check(code, EXIT_OK, "init")
    assert payload["status"] == "initialized"
    code, payload = run_cli(*args, "init")
    assert payload["status"] == "exists"
    print("BEAT 1  onboard:    project scaffolded; second init is a no-op")

    # BEAT 2 — operate: submit, watch it finish, read it back
    code, payload = run_cli(*args, "run", "submit", "--goal",
                            "write the onboarding report",
                            "--cap", "allow_commands=true",
                            "--run-id", "day1", "--stub")
    check(code, EXIT_OK, "submit")
    assert payload["outcome"] == "finished"
    code, payload = run_cli(*args, "run", "status", "day1")
    assert payload["answer"] == ("stub: nothing was executed for this "
                                 "goal (no model or steps were supplied)")
    assert payload["tokens_in"] > 0
    code, payload = run_cli(*args, "run", "list", "--last", "5")
    assert any(r["run_id"] == "day1" for r in payload["runs"])
    print("BEAT 2  operate:    day1 finished; status and list read the "
          "journal")

    # BEAT 3 — govern: manufacture a pending ask, decide it as the
    # operator would (the ask file is the queue's contract)
    adir = os.path.join(root, "runs", "approvals")
    os.makedirs(adir, exist_ok=True)
    with open(os.path.join(adir, "r9.intent-1.ask.json"), "w") as f:
        json.dump({"run_id": "r9", "intent_id": "intent-1",
                   "intent": {"kind": "run_command",
                              "argv": ["curl", "https://x.example"]},
                   "reason": "operator approval required"}, f)
    code, payload = run_cli(*args, "approvals", "list")
    check(code, EXIT_OK, "approvals list")
    assert payload["pending"] == 1
    code, payload = run_cli(*args, "approvals", "decide",
                            "r9.intent-1.ask.json", "--approve")
    check(code, EXIT_OK, "decide")
    assert payload["approved"] is True
    code, payload = run_cli(*args, "approvals", "list")
    assert payload["pending"] == 0
    code, payload = run_cli(*args, "journal", "tail", "-n", "1")
    assert payload["records"][-1]["type"] == "decision.human"
    print("BEAT 3  govern:     approval decided from the terminal; the "
          "decision is journaled")

    # BEAT 4 — observe
    code, payload = run_cli(*args, "journal", "verify")
    check(code, EXIT_OK, "verify")
    code, payload = run_cli(*args, "doctor")
    assert payload["count"] == 0
    code, payload = run_cli(*args, "metrics")
    assert "harnessos_" in payload["metrics"]
    code, payload = run_cli(*args, "dashboard")
    assert payload["total_runs"] >= 1
    print("BEAT 4  observe:    verify green, doctor clean, metrics and "
          "dashboard exported")

    # BEAT 5 — schedule: add from the terminal, one watch tick fires it.
    # The expression is every-minute; the tick's clock is anchored two
    # minutes ahead (the operator equivalent of "after the next slot").
    code, payload = run_cli(*args, "schedule", "add", "* * * * *",
                            "morning digest",
                            "--cap", "allow_commands=true",
                            "--id", "morning", "--stub")
    check(code, EXIT_OK, "schedule add")
    code, payload = run_cli(*args, "schedule", "ls")
    assert "morning" in payload["schedules"]
    import time
    now_ms = int(time.time() * 1000) + 120 * 1000
    code, payload = run_cli(*args, "watch", "--once", "--now", str(now_ms))
    check(code, EXIT_OK, "watch --once")
    sysj = os.path.join(root, "runs", "system.journal.jsonl")
    recs = [json.loads(l) for l in open(sysj) if l.strip()]
    fired = [r["payload"]["run_id"] for r in recs
             if r["type"] == "sched.completed"
             and r["payload"]["run_id"].startswith("morning.")]
    assert fired, "the morning schedule never fired"
    print(f"BEAT 5  schedule:   one watch tick fired {fired[0]} "
          "unattended")

    # BEAT 6 — durable: backup, corrupt, restore, verify green
    code, payload = run_cli(*args, "backup")
    check(code, EXIT_OK, "backup")
    backup_dir = payload["backup_dir"]
    with open(sysj, "a") as f:
        f.write('{"v": 1, "seq": 999, "bogus": true}\n')
    code, _ = run_cli(*args, "journal", "verify")
    check(code, EXIT_FAILURE, "verify corrupted")
    code, payload = run_cli(*args, "restore", backup_dir)
    check(code, EXIT_OK, "restore")
    code, payload = run_cli(*args, "journal", "verify")
    check(code, EXIT_OK, "verify restored")
    print("BEAT 6  durable:    corruption detected (exit 2), restore "
          "from backup, verify green again")

    # usage errors exit 1 with a JSON error payload
    code, payload = run_cli(*args, "run", "status", "ghost")
    check(code, EXIT_USAGE, "unknown run")
    print("BEAT 7  contract:   exit codes 0/1/2 behave; --json everywhere")

    print("OPERATOR DEMO: PASS")
    tmp.cleanup()


if __name__ == "__main__":
    main()
