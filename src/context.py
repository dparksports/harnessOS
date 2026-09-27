"""Context manager v0: assemble the model's working set from journal state.

The context window is L1 — small, hot, expensive. Handle-based tool results
appear here as ref + preview; the bytes stay in the artifact store. The
assembled context never exceeds the byte budget.
"""

import json

BUDGET_DEFAULT = 8192


def _record_line(rec: dict):
    """One journal record -> one context line (None = does not enter context)."""
    rtype, payload = rec["type"], rec["payload"]
    if rtype == "effect.executed":
        r = payload.get("receipt", {})
        kind = r.get("kind")
        if r.get("truncated"):
            return (f"{payload.get('intent_id')}: {kind} result -> "
                    f"{r.get('ref')} ({r.get('bytes')} bytes, truncated): "
                    f"{r.get('preview', '')}")
        if kind == "write_file":
            return (f"{payload.get('intent_id')}: wrote {r.get('path')} "
                    f"({r.get('bytes_written')} bytes)")
        if kind == "run_command":
            return (f"{payload.get('intent_id')}: ran {r.get('argv')} "
                    f"-> exit {r.get('exit_code')}")
        if kind == "read_file":
            return (f"{payload.get('intent_id')}: read {r.get('path')} "
                    f"({r.get('bytes_read')} bytes)")
        if kind == "fetch_url":
            return (f"{payload.get('intent_id')}: fetched {r.get('url')} "
                    f"({r.get('bytes')} bytes)")
        return f"{payload.get('intent_id')}: {kind}"
    if rtype == "intent.denied":
        return (f"{payload.get('intent_id')}: DENIED — {payload.get('reason')}")
    if rtype in ("intent.proposed", "intent.admitted", "model.turn",
                 "run.started", "run.resumed"):
        return None  # bookkeeping; the effects and denials carry the state
    if rtype == "run.finished":
        return f"finished: {payload.get('answer')}"
    return None


def build_context(records, goal: str, capabilities: dict,
                  budget: int = BUDGET_DEFAULT, memory_hits=None) -> str:
    """Sections carry [MARKERS] so the profiler can attribute input tokens.
    Pinned goal + capabilities first, then newest-first journal lines, plus
    recalled memory hits when the run holds the allow_memory grant."""
    header = (f"[GOAL]\ngoal: {goal}\n"
              f"[CAPABILITIES]\ncapabilities: "
              f"{json.dumps(capabilities, sort_keys=True)}\n")
    results, history = [], []
    for rec in records:
        line = _record_line(rec)
        if line is None:
            continue
        (results if rec["type"] == "effect.executed" else history).append(line)
    lines = results[::-1] + history[::-1]  # newest first, results before history

    memory_lines = [f"run={hit['run_id']} seq={hit['seq']}: {hit['snippet']}"
                    for hit in (memory_hits or [])]

    size = len(header) + len("[RESULTS]\n") + len("[HISTORY]\n")
    kept_memory, kept_results, kept_history = [], [], []
    for bucket, pool in ((kept_memory, memory_lines),
                         (kept_results, results[::-1]),
                         (kept_history, history[::-1])):
        for line in pool:
            if size + len(line) + 1 > budget - 1:
                continue
            size += len(line) + 1
            bucket.append(line)
    text = header
    if kept_memory:
        text += "[MEMORY]\n" + "\n".join(kept_memory) + "\n"
    text += "[RESULTS]\n" + "\n".join(kept_results)
    text += "\n[HISTORY]\n" + "\n".join(kept_history)
    return text[:budget]
