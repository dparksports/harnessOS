#!/usr/bin/env python3
"""Audit CLI: python3 src/cli.py replay <journal.jsonl>

Read-only. Verifies the hash chain, prints the record table, then the audit
trail: every effect traced to its admission and capability grant, every denial
with its reason. Exit 0 = chain valid.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ledger import ChainError, verify_chain  # noqa: E402
from protocol import (  # noqa: E402
    EFFECT_EXECUTED, INTENT_ADMITTED, INTENT_DENIED, INTENT_PROPOSED,
    MODEL_TURN, RUN_FINISHED, RUN_RESUMED, RUN_STARTED,
)


def summarize(rec):
    p = rec["payload"]
    if rec["type"] == RUN_STARTED:
        return f"run={p['run_id']} goal={p['goal'][:60]}"
    if rec["type"] == RUN_RESUMED:
        return f"run={p['run_id']} from_seq={p['from_seq']}"
    if rec["type"] == MODEL_TURN:
        return f"turn={p['index']} kind={p['response'].get('kind')}"
    if rec["type"] == INTENT_PROPOSED:
        intent = p["intent"]
        detail = intent.get("path") or " ".join(intent.get("argv", []))
        return f"{p['intent_id']} {intent['kind']}: {detail[:60]}"
    if rec["type"] == INTENT_ADMITTED:
        return f"{p['intent_id']} capability={p['capability']}"
    if rec["type"] == INTENT_DENIED:
        return f"{p['intent_id']} reason={p['reason']}"
    if rec["type"] == EFFECT_EXECUTED:
        r = p["receipt"]
        if "bytes_written" in r:
            detail = f"{r['bytes_written']} bytes"
        elif "exit_code" in r:
            detail = f"exit={r['exit_code']}"
        else:
            detail = r.get("error", "?")
        return f"{p['intent_id']} receipt={r['kind']} ({detail})"
    if rec["type"] == RUN_FINISHED:
        return f"answer={p['answer']}"
    return ""


def audit_trail(records):
    started = {}
    proposed = {}
    lines = []
    for rec in records:
        t, p = rec["type"], rec["payload"]
        if t == RUN_STARTED:
            started[p["run_id"]] = rec
        elif t == INTENT_PROPOSED:
            proposed[(p["run_id"], p["intent_id"])] = p["intent"]
        elif t == INTENT_ADMITTED:
            run_id, intent_id = p["run_id"], p["intent_id"]
            intent = proposed.get((run_id, intent_id), {})
            detail = intent.get("path") or " ".join(intent.get("argv", []))
            lines.append(
                f"effect trace: intent {intent_id} ({detail}) in run "
                f"{run_id} <- admitted by grant {p['capability']!r} "
                f"({p['reason']}) [run.started seq "
                f"{started[run_id]['seq'] if run_id in started else '?'}]")
        elif t == INTENT_DENIED:
            lines.append(f"denied: intent {p['intent_id']} in run "
                         f"{p['run_id']} <- {p['reason']}")
    return lines


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "replay":
        sys.exit("usage: python3 src/cli.py replay <journal.jsonl>")
    path = sys.argv[2]
    if not os.path.exists(path):
        sys.exit(f"no such journal: {path}")

    with open(path) as f:
        records = [json.loads(line) for line in f if line.strip()]

    try:
        verify_chain(records)
    except ChainError as e:
        sys.exit(f"CHAIN BROKEN: {e}")

    print(f"journal: {path}  ({len(records)} records, chain OK)")
    print()
    print(f"{'seq':>4}  {'type':<17} detail")
    for rec in records:
        print(f"{rec['seq']:>4}  {rec['type']:<17} {summarize(rec)}")

    print()
    print("audit trail:")
    for line in audit_trail(records):
        print(f"  {line}")

    effects = sum(1 for r in records if r["type"] == EFFECT_EXECUTED)
    denials = sum(1 for r in records if r["type"] == INTENT_DENIED)
    print(f"\nsummary: {effects} effects traced to capability grants, "
          f"{denials} denials on the record")
    sys.exit(0)


if __name__ == "__main__":
    main()
