"""Context manager v0: assemble the model's working set from journal state.

The context window is L1 — small, hot, expensive. Handle-based tool results
appear here as ref + preview; the bytes stay in the artifact store. The
assembled context never exceeds the byte budget.

Review fixes:
- every effect kind renders what the model needs from it (listings, sensor
  readings, routed targets, spawned children); errors and raised effects are
  stated, no longer collapsed to a bare "<id>: <kind>";
- a superseded fence and a pending human ask are visible;
- a claim's CURRENT verdict governs its effect: an observed claim with no
  verdict is withheld (fail closed), and a later human verdict replaces the
  one it flips.
"""

import json

BUDGET_DEFAULT = 8192
INLINE_SHOWN = 400     # chars of inline content shown per line
LISTING_SHOWN = 40     # names shown for one directory listing


def _short(text: str, limit: int = INLINE_SHOWN) -> str:
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _record_line(rec: dict):
    """One journal record -> one context line
    (None = does not enter context)."""
    rtype, payload = rec["type"], rec["payload"]
    intent_id = payload.get("intent_id")
    if rtype == "effect.superseded":
        return (f"{intent_id}: effect SUPERSEDED — {payload.get('reason')}")
    if rtype == "effect.executed":
        r = payload.get("receipt") or {}
        kind = r.get("kind")
        if r.get("__waiting__"):
            return f"{intent_id}: {kind} suspended — {r.get('error')}"
        if r.get("raised"):
            # synthesized from an exception: the outcome is unknown
            return f"{intent_id}: {kind} RAISED — {r.get('error')}"
        if r.get("error"):
            return f"{intent_id}: {kind} FAILED — {r.get('error')}"
        if r.get("truncated"):
            return (f"{intent_id}: {kind} result -> "
                    f"{r.get('ref')} ({r.get('bytes')} bytes, truncated): "
                    f"{r.get('preview', '')}")
        if kind == "write_file":
            return (f"{intent_id}: wrote {r.get('path')} "
                    f"({r.get('bytes_written')} bytes)")
        if kind == "run_command":
            line = (f"{intent_id}: ran {r.get('argv')} "
                    f"-> exit {r.get('exit_code')}")
            if r.get("stdout_preview"):
                line += f"; stdout: {_short(r['stdout_preview'])}"
            if r.get("stderr_preview"):
                line += f"; stderr: {_short(r['stderr_preview'])}"
            return line
        if kind == "read_file":
            # inline content (under INLINE_LIMIT by the pass-by-reference
            # rule) is the model's working set — a handle that drops it
            # leaves the agent blind to what it just read (found live:
            # the agent refused to fabricate a summary it couldn't see
            # the inputs for, which is correct behavior over a context
            # bug). Capped per line; the byte budget governs the total.
            content = r.get("content")
            if content is not None:
                return (f"{intent_id}: read {r.get('path')} "
                        f"({r.get('bytes_read')} bytes): {_short(content)}")
            return (f"{intent_id}: read {r.get('path')} "
                    f"({r.get('bytes_read')} bytes) -> {r.get('ref')}")
        if kind == "fetch_url":
            content = r.get("content")
            where = r.get("url")
            if r.get("final_url") and r["final_url"] != where:
                where = f"{where} -> {r['final_url']}"
            if content is not None:
                return (f"{intent_id}: fetched {where} "
                        f"({r.get('bytes')} bytes): {_short(content)}")
            return (f"{intent_id}: fetched {where} ({r.get('bytes')} bytes) "
                    f"-> {r.get('ref')}")
        if kind == "list_dir":
            names = [e.get("name") for e in (r.get("entries") or [])]
            shown = ", ".join(str(n) for n in names[:LISTING_SHOWN])
            more = "" if len(names) <= LISTING_SHOWN \
                else f", ... (+{len(names) - LISTING_SHOWN} more)"
            return (f"{intent_id}: listed {r.get('path') or '.'} "
                    f"({r.get('count')} entries): {shown}{more}")
        if kind == "device_read":
            line = (f"{intent_id}: read sensor {r.get('device')}."
                    f"{r.get('reading')} = {r.get('value')} "
                    f"{r.get('unit') or ''}")
            if r.get("bounds"):
                line += f" (bounds {r.get('bounds')})"
            return line.strip()
        if kind == "device_command":
            state = r.get("state") or r.get("status") or "commanded"
            return f"{intent_id}: device {r.get('device')} -> {state}"
        if kind == "spawn_run":
            return f"{intent_id}: spawned child run {r.get('child_run_id')}"
        if kind == "fork":
            return f"{intent_id}: forked run {r.get('child_run_id')}"
        if kind == "skill_run":
            line = (f"{intent_id}: skill run — {r.get('steps_executed')} "
                    f"steps executed")
            if r.get("answer") is not None:
                line += f": {_short(r['answer'])}"
            return line
        if kind == "model_infer":
            return (f"{intent_id}: model {r.get('model_name')}({r.get('x')}) "
                    f"= {r.get('y')}")
        if kind == "model_route":
            return (f"{intent_id}: router {r.get('router_name')}({r.get('x')}) "
                    f"-> {r.get('routed_to')} = {r.get('y')}")
        if kind == "model_merge":
            return f"{intent_id}: merged {r.get('merged_name')}"
        if kind == "eval_run":
            return (f"{intent_id}: eval {r.get('model_name')} on "
                    f"{r.get('suite_name')}: passed={r.get('passed')} "
                    f"max_error={r.get('max_error')}")
        if kind == "train_start":
            return (f"{intent_id}: training started as run "
                    f"{r.get('train_run_id')}")
        if kind == "train_finetune":
            return (f"{intent_id}: finetune of {r.get('adapter_name')} started "
                    f"as run {r.get('train_run_id')}")
        if kind == "agent_negotiate":
            return (f"{intent_id}: negotiation with {r.get('target_agent')} "
                    f"accepted={r.get('accepted')}")
        if kind == "agent_message":
            return f"{intent_id}: message sent to {r.get('target_agent')}"
        if kind == "package_install":
            return (f"{intent_id}: installed skill {r.get('skill_id')}"
                    + (" (already present)" if r.get("deduped") else ""))
        if kind == "update_apply":
            detail = r.get("version") or r.get("slot") or "ok"
            return f"{intent_id}: update applied — {detail}"
        return f"{intent_id}: {kind}"
    if rtype == "intent.denied":
        return (f"{intent_id}: DENIED — {payload.get('reason')}")
    if rtype == "intent.asked":
        return (f"{intent_id}: waiting for human approval — "
                f"{payload.get('reason')}")
    if rtype == "run.parked":
        return f"{intent_id}: parked on event {payload.get('event')}"
    if rtype in ("intent.proposed", "intent.admitted", "model.turn",
                 "run.started", "run.resumed", "run.waiting", "effect.commit",
                 "run.spawned", "journal.snapshot"):
        return None  # bookkeeping; the effects and denials carry the state
    if rtype == "run.finished":
        return f"finished: {payload.get('answer')}"
    return None


def assert_stable(context_a: str, context_b: str) -> None:
    """M7-0 guard: identical journal state must assemble identical context
    text — prefix stability is an ABI contract, nondeterminism breaks it."""
    if context_a != context_b:
        raise ValueError("context assembly is unstable for identical state")


def claim_verdicts(records) -> dict:
    """intent_id -> {'claim_id', 'source_ref', 'verdict'} with each claim's
    CURRENT verdict. The journal is append-only, so a later verdict record
    for a claim (a human flipping a quarantine) is the one in force; a
    claim observed without any verdict counts as quarantined."""
    claims = {}
    latest = {}
    for rec in records:
        payload = rec["payload"]
        if rec["type"] == "claim.observed":
            cid = payload.get("claim_id")
            entry = claims.setdefault(payload.get("intent_id"), {})
            entry["claim_id"] = cid
            entry["source_ref"] = payload.get("source_ref")
            entry["verdict"] = latest.get(cid, "quarantined")
        elif rec["type"] == "claim.verdict":
            cid = payload.get("claim_id")
            latest[cid] = payload.get("verdict")
            for entry in claims.values():
                if entry.get("claim_id") == cid:
                    entry["verdict"] = payload.get("verdict")
    return claims


def build_context(records, goal: str, capabilities: dict,
                  budget: int = BUDGET_DEFAULT, memory_hits=None) -> str:
    """Sections carry [MARKERS] so the profiler can attribute input tokens.
    The believe pipe (M5): effects with a verified claim land in [FACTS];
    quarantined/rejected claims appear in [QUARANTINE] with their bytes
    withheld from the context entirely."""
    public_caps = {k: v for k, v in (capabilities or {}).items()
                   if not k.startswith("_")}  # policy internals stay out
    header = (f"[GOAL]\ngoal: {goal}\n"
              f"[CAPABILITIES]\ncapabilities: "
              f"{json.dumps(public_caps, sort_keys=True)}\n")

    claims = claim_verdicts(records)

    results, facts, quarantine, history = [], [], [], []
    for rec in records:
        if rec["type"] in ("claim.observed", "claim.verdict"):
            continue  # represented through their effects
        line = _record_line(rec)
        if line is None:
            continue
        if rec["type"] == "effect.executed":
            entry = claims.get(rec["payload"].get("intent_id"))
            if entry and entry.get("verdict") == "verified":
                facts.append(f"verified claim: {line}")
                continue
            if entry:
                # quarantined, rejected, or never verified: withheld
                quarantine.append(
                    f"claim {str(entry['claim_id'])[:21]} from "
                    f"{entry['source_ref']} — {entry.get('verdict')}, "
                    f"content withheld")
                continue
            results.append(line)
        else:
            history.append(line)

    memory_lines = [f"run={hit['run_id']} seq={hit['seq']}: {hit['snippet']}"
                    for hit in (memory_hits or [])]

    size = (len(header) + len("[MEMORY]\n") + len("[RESULTS]\n")
            + len("[FACTS]\n") + len("[QUARANTINE]\n") + len("[HISTORY]\n"))
    buckets_raw = []
    for marker, pool in (("[MEMORY]", memory_lines[::-1]),
                         ("[RESULTS]", results[::-1]),
                         ("[FACTS]", facts[::-1]),
                         ("[QUARANTINE]", quarantine[::-1]),
                         ("[HISTORY]", history[::-1])):
        kept = []
        for line in pool:
            if size + len(line) + 1 > budget - 1:
                continue
            size += len(line) + 1
            kept.append(line)
        buckets_raw.append((marker, kept))

    text = header
    for marker, kept in buckets_raw:
        if kept:
            text += marker + "\n" + "\n".join(kept) + "\n"
    return text[:budget]
