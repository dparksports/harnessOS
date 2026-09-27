"""The profiler: token attribution per run (M1-4, efficiency Stage 1).

Measurement only — no optimization lives here. Input tokens are attributed to
context sections via the [MARKERS] the context builder emits.
"""

MARKERS = ["[GOAL]", "[CAPABILITIES]", "[MEMORY]", "[RESULTS]", "[FACTS]",
           "[QUARANTINE]", "[HISTORY]"]


def _section_lengths(context: str) -> dict:
    positions = []
    for marker in MARKERS:
        index = context.find(marker)
        if index >= 0:
            positions.append((marker, index))
    positions.sort(key=lambda pair: pair[1])
    lengths = {}
    for j, (marker, start) in enumerate(positions):
        end = positions[j + 1][1] if j + 1 < len(positions) else len(context)
        lengths[marker] = end - start
    return lengths


def profile_journal(records) -> dict:
    turns = [r for r in records
             if r["type"] == "model.turn"
             and (r["payload"].get("usage") or {}).get("input_tokens")
             is not None]
    effects = sum(1 for r in records if r["type"] == "effect.executed")
    denials = sum(1 for r in records if r["type"] == "intent.denied")
    if not turns:
        return {"available": False, "turns": 0, "effects": effects,
                "denials": denials,
                "reason": "no usage data in this journal"}

    per_turn = []
    category_totals = {m: 0 for m in MARKERS}
    for turn in turns:
        payload = turn["payload"]
        usage = payload["usage"]
        lengths = _section_lengths(payload.get("context") or "")
        total_chars = sum(lengths.values()) or 1
        attribution = {
            marker: round(lengths.get(marker, 0) / total_chars
                          * usage["input_tokens"])
            for marker in MARKERS}
        for marker, value in attribution.items():
            category_totals[marker] += value
        per_turn.append({"index": payload["index"],
                         "in": usage["input_tokens"],
                         "out": usage["output_tokens"],
                         "attr": attribution})

    growth = {m: (per_turn[-1]["attr"][m] - per_turn[0]["attr"][m])
              if len(per_turn) > 1 else 0 for m in MARKERS}
    top_lever = (max(growth, key=growth.get) if len(per_turn) > 1
                 else max(category_totals, key=category_totals.get))
    return {
        "available": True,
        "turns": len(per_turn),
        "per_turn": per_turn,
        "totals": {"in": sum(t["in"] for t in per_turn),
                   "out": sum(t["out"] for t in per_turn)},
        "category_totals": category_totals,
        "growth": growth,
        "top_lever": top_lever,
        "effects": effects,
        "denials": denials,
    }
