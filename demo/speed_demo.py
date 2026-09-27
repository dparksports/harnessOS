#!/usr/bin/env python3
"""M7 demo: the same task four ways — naive, prefix-stable, memoized,
tiered — with the numbers on the wall, plus a quota rejection.

BEAT 1  naive:       the research-shaped task with no optimization policies
BEAT 2  memoized:    the identical task served from the turn cache (0 usage)
BEAT 3  tiered:      model policy routes steps; per-turn tier fields shown
BEAT 4  quota:       a project over its token quota is refused at submission
Run: .venv/bin/python demo/speed_demo.py
"""

import json
import os
import shutil
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from learning import cost_curve  # noqa: E402
from ledger import LogicalClock, verify_chain  # noqa: E402
from model import CannedModel, TieredCannedModel  # noqa: E402
from profiler import prefix_share, profile_journal  # noqa: E402
from scheduler import QuotaExceeded, RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "speed-demo")  # own namespace (wiped)


def greeting_steps(name):
    steps = [{"kind": "intent", "intent": {
        "kind": "write_file", "path": f"{name}-{i}.txt", "content": "hello"}}
        for i in range(1, 6)]
    steps.append({"kind": "final", "answer": "task complete"})
    return steps


def journal_records(run_id):
    with open(os.path.join(RUNS, run_id, "journal.jsonl")) as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    mgr = RunManager(RUNS, max_workers=1)

    # BEAT 1 — naive: no optimization policies
    mgr.submit(RunSpec(goal="write the greeting files", run_id="naive",
                       capabilities={"allow_commands": []},
                       model=CannedModel(greeting_steps("naive")),
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    naive = profile_journal(journal_records("naive"))
    share = prefix_share(journal_records("naive"))
    print(f"BEAT 1  naive:       {naive['turns']} turns / "
          f"{naive['totals']['in'] + naive['totals']['out']} tokens; "
          f"prefix_share {share['mean']}")

    # BEAT 2 — memoized: the identical task with cache_policy enabled
    memo_caps = {"allow_commands": [], "cache_policy": {"persist": True}}
    mgr.submit(RunSpec(goal="write the greeting files", run_id="memo-a",
                       capabilities=dict(memo_caps),
                       model=CannedModel(greeting_steps("memo-a")),
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    mgr.submit(RunSpec(goal="write the greeting files", run_id="memo-b",
                       capabilities=dict(memo_caps),
                       model=CannedModel(greeting_steps("memo-a")),
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    memo_b = profile_journal(journal_records("memo-b"))
    curve = cost_curve(naive, memo_b)
    assert curve["decay_ratio"] < 0.5, curve
    print(f"BEAT 2  memoized:    second identical run served from the turn "
          f"cache — {curve['skill_tokens']} tokens, decay_ratio "
          f"{curve['decay_ratio']}")

    # BEAT 3 — tiered: routine steps to the small model
    mgr.registry.register("model_policy", "speed-policy", {
        "routine": {"model": "small"}, "complex": {"model": "large"},
        "rule": {"max_context_tokens": 10 ** 9}}, "op")
    tiers = {"routine": CannedModel(greeting_steps("tiered"), name="small"),
             "complex": CannedModel([{"kind": "final",
                                      "answer": "complex"}], name="large")}
    mgr.submit(RunSpec(goal="write the greeting files", run_id="tiered",
                       capabilities={"allow_commands": [],
                                     "model_policy": "speed-policy"},
                       model=TieredCannedModel(tiers["routine"],
                                               tiers["complex"]),
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    tier_fields = [r["payload"].get("tier") for r in
                   journal_records("tiered") if r["type"] == "model.turn"]
    assert tier_fields and all(t == "routine" for t in tier_fields), tier_fields
    print(f"BEAT 3  tiered:      {len(tier_fields)} steps all dispatched to "
          f"the routine (small) tier: {tier_fields}")

    # BEAT 4 — quota: the project's token budget is enforced at submission
    quota_dir = os.path.join(RUNS, "quota-project")
    shutil.rmtree(quota_dir, ignore_errors=True)  # fresh quota accounting
    qmgr = RunManager(quota_dir, max_workers=1, project_quota_tokens=100)
    qmgr.submit(RunSpec(goal="over budget", run_id="over-quota",
                        capabilities={"allow_commands": []},
                        model=CannedModel(greeting_steps("o")),
                        clock=LogicalClock(BASE_MS)))
    qmgr.run_all()
    try:
        qmgr.submit(RunSpec(goal="one more", run_id="over-quota-2",
                            capabilities={"allow_commands": []},
                            model=CannedModel(greeting_steps("o2")),
                            clock=LogicalClock(BASE_MS)))
        raise AssertionError("quota not enforced")
    except QuotaExceeded:
        pass
    exceeded = [r for r in qmgr.sysj.records if r["type"] == "quota.exceeded"]
    print(f"BEAT 4  quota:       project over {100}-token quota refused at "
          f"submission; quota.exceeded journaled x{len(exceeded)}")

    verify_chain([json.loads(line)
                  for line in open(os.path.join(RUNS,
                                                "system.journal.jsonl"))
                  if line.strip()])
    print("chains OK: speed-demo namespace verified")
    print("SPEED DEMO: PASS")


if __name__ == "__main__":
    main()
