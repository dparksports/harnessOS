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
from profiler import MARKERS, profile_journal  # noqa: E402
from protocol import (  # noqa: E402
    EFFECT_EXECUTED, INTENT_ADMITTED, INTENT_DENIED, INTENT_PROPOSED,
    MODEL_TURN, RUN_FINISHED, RUN_RESUMED, RUN_STARTED, RUN_SPAWNED,
    SCHED_COMPLETED, SCHED_DEQUEUED, SCHED_ENQUEUED,
)


def cmd_profile(path, records):
    report = profile_journal(records)
    if not report["available"]:
        print(f"profile: {path} — {report['reason']}")
        return
    print(f"profile: {path}  ({report['turns']} turns, "
          f"effects={report['effects']}, denials={report['denials']})")
    print(f"{'turn':>4} {'in':>6} {'out':>6}   "
          + "  ".join(f"{m + '%':>9}" for m in MARKERS))
    for turn in report["per_turn"]:
        attr = turn["attr"]
        total = sum(attr.values()) or 1
        shares = "  ".join(f"{attr[m] * 100 // total:>8}%" for m in MARKERS)
        print(f"{turn['index']:>4} {turn['in']:>6} {turn['out']:>6}   {shares}")
    print(f"totals: in={report['totals']['in']} out={report['totals']['out']}")
    print("category totals: "
          + ", ".join(f"{m}={v}" for m, v in report["category_totals"].items()))
    print(f"top lever: {report['top_lever']}")


def summarize(rec):
    p = rec["payload"]
    if rec["type"] == RUN_STARTED:
        return f"run={p['run_id']} goal={p['goal'][:60]}"
    if rec["type"] == RUN_RESUMED:
        return f"run={p['run_id']} from_seq={p['from_seq']}"
    if rec["type"] == MODEL_TURN:
        usage = p.get("usage") or {}
        tail = (f" in={usage.get('input_tokens')} "
                f"out={usage.get('output_tokens')}"
                if usage.get("input_tokens") is not None else "")
        return f"turn={p['index']} kind={p['response'].get('kind')}{tail}"
    if rec["type"] == INTENT_PROPOSED:
        intent = p["intent"]
        detail = (intent.get("path") or " ".join(intent.get("argv", []) or [])
                  or intent.get("url", ""))
        return f"{p['intent_id']} {intent['kind']}: {detail[:60]}"
    if rec["type"] == INTENT_ADMITTED:
        return f"{p['intent_id']} capability={p['capability']}"
    if rec["type"] == INTENT_DENIED:
        return f"{p['intent_id']} reason={p['reason']}"
    if rec["type"] == EFFECT_EXECUTED:
        return f"{p['intent_id']} {effect_detail(p['receipt'])}"
    if rec["type"] == RUN_SPAWNED:
        return f"child={p['child_run_id']} goal={p['child_goal'][:40]}"
    if rec["type"] == SCHED_ENQUEUED:
        parent = f" parent={p['parent_run_id']}" if p.get("parent_run_id") else ""
        return f"run={p['run_id']}{parent}"
    if rec["type"] == SCHED_DEQUEUED:
        return f"run={p['run_id']} worker={p['worker']}"
    if rec["type"] == SCHED_COMPLETED:
        return (f"run={p['run_id']} outcome={p['outcome']} "
                f"tokens={p.get('tokens_in', 0)}/{p.get('tokens_out', 0)}")
    if rec["type"] == RUN_FINISHED:
        return f"answer={p['answer']}"
    return ""


def effect_detail(r):
    kind = r.get("kind")
    if "bytes_written" in r:
        return f"receipt={kind} ({r['bytes_written']} bytes written)"
    if "exit_code" in r:
        detail = f"exit={r['exit_code']}"
        if r.get("stdout_ref"):
            detail += f" out={r['stdout_ref']} ({r.get('stdout_bytes', '?')}B)"
        return f"receipt={kind} ({detail})"
    if r.get("truncated"):
        return (f"receipt={kind} ({r.get('ref')} <- {r.get('bytes')} bytes, "
                f"handle)")
    if "bytes_read" in r:
        return f"receipt={kind} ({r.get('bytes_read')} bytes inline)"
    if "bytes" in r:
        return f"receipt={kind} ({r.get('bytes')} bytes inline)"
    if "error" in r:
        return f"receipt={kind} (error: {r['error']})"
    return f"receipt={kind}"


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
            detail = (intent.get("path") or " ".join(intent.get("argv", []) or [])
                      or intent.get("url", ""))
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
    args = sys.argv[1:]
    if not args or args[0] not in ("replay", "profile", "search",
                                   "cost-curve"):
        sys.exit("usage: python3 src/cli.py replay|profile <journal.jsonl> | "
                 "search <query> [runs_dir] | "
                 "cost-curve <manual_journal> <skill_journal>")
    if args[0] == "search":
        from memory import MemoryIndex
        query = args[1]
        runs_dir = args[2] if len(args) > 2 else "runs"
        index = MemoryIndex(runs_dir).rebuild()
        hits = index.search(query)
        print(f"search: {query!r} — {len(hits)} hits (index rebuilt "
              f"from {runs_dir})")
        for hit in hits:
            print(f"  run={hit['run_id']} seq={hit['seq']} "
                  f"score={hit['score']}: {hit['snippet']}")
        sys.exit(0)
    if args[0] == "cost-curve":
        from learning import cost_curve
        from profiler import profile_journal as pj

        def load(path):
            with open(path) as f:
                return [json.loads(line) for line in f if line.strip()]

        manual = pj(load(args[1]))
        skill = pj(load(args[2]))
        curve = cost_curve(manual, skill)
        print(f"cost curve: manual {curve['manual_turns']} turns / "
              f"{curve['manual_tokens']} tokens; skill "
              f"{curve['skill_turns']} turns / {curve['skill_tokens']} "
              f"tokens; decay_ratio={curve['decay_ratio']}")
        sys.exit(0)
    if len(args) != 2:
        sys.exit("usage: python3 src/cli.py replay|profile <journal.jsonl>")
    command, path = args[0], args[1]
    if not os.path.exists(path):
        sys.exit(f"no such journal: {path}")

    with open(path) as f:
        records = [json.loads(line) for line in f if line.strip()]

    try:
        verify_chain(records)
    except ChainError as e:
        sys.exit(f"CHAIN BROKEN: {e}")

    if command == "profile":
        cmd_profile(path, records)
        sys.exit(0)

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
