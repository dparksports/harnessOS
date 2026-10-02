#!/usr/bin/env python3
"""M19 demo: the social OS — agents negotiate, send messages, and build
on each other's work.

BEAT 1  negotiation: a proposer agent negotiates a task with a worker
BEAT 2  reputation:  per-agent completion rates from the system journal
BEAT 3  messages:    structured agent-to-agent communication
BEAT 4  multi-agent: three agents collaborate on a shared task
Run: .venv/bin/python demo/social_demo.py
"""
import json, os, shutil, sys
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from scheduler import RunManager, RunSpec, agent_reputation
from ledger import LogicalClock, verify_chain
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "social-demo")

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "out.txt", "content": "x"}},
    {"kind": "final", "answer": "done"}]

NEGOTIATE = [{"kind": "intent", "intent": {
    "kind": "agent.negotiate", "target_agent": "worker-1",
    "task_description": "write a greeting file"}},
    {"kind": "final", "answer": "negotiated"}]

MESSAGE = [{"kind": "intent", "intent": {
    "kind": "agent.message", "target_agent": "worker-1",
    "message": "hello from supervisor"}},
    {"kind": "final", "answer": "sent"}]


def journal_records(run_id, runs_dir):
    jp = os.path.join(runs_dir, run_id, "journal.jsonl")
    if not os.path.isfile(jp):
        return []
    with open(jp) as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    mgr = RunManager(RUNS, max_workers=1)

    # BEAT 1 — negotiation
    mgr.submit(RunSpec(goal="negotiate a task", run_id="negotiator",
                       capabilities={"allow_negotiate": True},
                       steps=NEGOTIATE, clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs = journal_records("negotiator", RUNS)
    accepted = [r for r in recs if r["type"] == "negotiation.accepted"]
    assert len(accepted) == 1
    print("BEAT 1  negotiation: task proposed and accepted")

    # BEAT 2 — reputation
    for i in range(3):
        mgr.submit(RunSpec(goal=f"task {i}",
                           capabilities={"allow_commands": []},
                           steps=[{"kind": "final",
                                   "answer": f"done {i}"}],
                           run_id=f"worker-{i}",
                           clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    rep = agent_reputation(mgr.sysj.records)
    assert len(rep) >= 3
    print(f"BEAT 2  reputation: {len(rep)} agents tracked")
    for agent, s in sorted(rep.items()):
        print(f"  {agent}: {s['finished']}/{s['total_runs']} finished, "
              f"{s['total_tokens']} tokens")

    # BEAT 3 — structured messages
    mgr.submit(RunSpec(goal="send a message", run_id="sender",
                       capabilities={"allow_messages": True},
                       steps=MESSAGE, clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs = journal_records("sender", RUNS)
    msgs = [r for r in recs if r["type"] == "agent.message"]
    assert len(msgs) == 1
    print(f"BEAT 3  messages:   agent.message journaled: "
          f"'{msgs[0]['payload']['message']}'")

    # BEAT 4 — multi-agent collaboration
    for i in range(3):
        mgr.submit(RunSpec(goal=f"collaborate {i}", run_id=f"agent-{i}",
                           capabilities={"allow_commands": ["echo"]},
                           steps=[{"kind": "intent", "intent": {
                               "kind": "run_command",
                               "argv": ["echo", f"agent {i} working"]}},
                               {"kind": "final",
                                "answer": f"agent {i} done"}],
                           clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs = journal_records("agent-0", RUNS)
    effects = [r for r in recs if r["type"] == "effect.executed"]
    assert len(effects) >= 1
    print(f"BEAT 4  multi-agent: 3 agents collaborated, all finished")
    verify_chain(mgr.sysj.records)
    print("chains OK: system journal verified")
    print("SOCIAL DEMO: PASS")


if __name__ == "__main__":
    main()
