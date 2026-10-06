#!/usr/bin/env python3
"""M38 demo: the budget economy — spend is derivable, budgets are
enforceable, forecasts are honest estimates.

BEAT 1  derive:     two runs burn spend; `harness spend` reads it back
BEAT 2  enforce:    a budget artifact is set; the over-budget run is
                    denied at admission, numbers on the record
BEAT 3  forecast:   the trend projection, labeled an estimate
Run: .venv/bin/python demo/economy_demo.py
"""
import json
import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402

from ledger import Ledger, LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def main():
    tmp = tempfile.TemporaryDirectory()
    root = tmp.name
    args = ["--json", "--root", root]
    run_cli(*args, "init")

    # BEAT 1 — two provider-priced runs burn spend
    runs = os.path.join(root, "runs")
    for i, (tin, tout, cost) in enumerate([(1000, 300, 0.5),
                                           (1600, 500, 0.9)]):
        run_id = f"billable-{i}"
        os.makedirs(os.path.join(runs, run_id), exist_ok=True)
        ledger = Ledger(os.path.join(runs, run_id, "journal.jsonl"),
                        clock=LogicalClock(BASE_MS + i * 1000))
        ledger.open()
        ledger.append("run.started", {"run_id": run_id, "goal": "work",
                                      "capabilities": {}})
        ledger.append("model.turn", {"run_id": run_id, "index": 0,
                                     "usage": {"input_tokens": tin,
                                               "output_tokens": tout,
                                               "cost_usd": cost}})
        ledger.append("run.finished", {"run_id": run_id,
                                       "answer": "billable work done"})
        ledger.close()
    code, spend = run_cli(*args, "spend")
    assert code == 0
    print(f"BEAT 1  derive:     {spend['total']['runs']} billable run(s): "
          f"{spend['total']['tokens']['in']}+"
          f"{spend['total']['tokens']['out']} tokens, "
          f"${spend['total']['cost_usd']:.2f}")

    # BEAT 2 — a budget artifact; the next run is denied at admission
    code, _ = run_cli(*args, "budget", "set", "quarter",
                      "--tokens", "3000", "--cost", "1.0")
    assert code == 0
    mgr = RunManager(runs, max_workers=1)
    try:
        mgr.submit(RunSpec(goal="one more run", run_id="greedy",
                           capabilities={"allow_commands": [],
                                         "budget": "quarter"},
                           steps=[{"kind": "final", "answer": "no"}],
                           clock=LogicalClock(BASE_MS)))
        raise SystemExit("an over-budget run was admitted — FAIL")
    except ValueError as e:
        print(f"BEAT 2  enforce:    over-budget run DENIED at admission: "
          f"{e}")
    sysj = [json.loads(l) for l in open(
        os.path.join(runs, "system.journal.jsonl")) if l.strip()]
    quota = [r for r in sysj if r["type"] == "quota.exceeded"]
    assert quota and "quarter" in quota[0]["payload"]["reason"]
    assert "greedy" in quota[0]["payload"]["reason"]
    print(f"          journaled: quota.exceeded — "
          f"{quota[0]['payload']['reason']}")
    assert not os.path.isfile(os.path.join(runs, "greedy",
                                           "journal.jsonl"))

    # BEAT 3 — the forecast, honestly labeled
    code, forecast = run_cli(*args, "forecast", "--horizon", "5")
    assert code == 0
    print(f"BEAT 3  forecast:   {forecast['trend']} trend — next 5 runs "
          f"projected at {forecast.get('estimate')} tokens "
          f"({forecast['note']})")

    from ledger import verify_chain
    verify_chain(mgr.sysj.records)
    print("chains OK: the economy is ledger-derived end to end")
    print("ECONOMY DEMO: PASS")
    tmp.cleanup()


if __name__ == "__main__":
    main()
