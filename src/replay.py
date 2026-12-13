"""Journal replay: the pure fold that turns records into resume state.

Resume is a replay of the journal. Two things perform that replay — the
agent, which resumes one run, and journal compaction, which must carry into
its `journal.snapshot` record the resume state of the records it archives.
They share this fold so they can never disagree about what a resume needs
(a compaction that forgot a durable fence commit would let a non-idempotent
effect fire twice; one that forgot `run.started` restarted a run's budgets).

State per run:

    started / finished        the run.started / run.finished records
    model_turns               every model.turn journaled
    cumulative_tokens         input + output tokens over those turns
    effects                   effect.executed records
    trailing_turn             a model.turn whose response was never processed
    pending_intent            an intent.proposed awaiting a decision
    admitted_not_executed     an admitted intent awaiting its effect
                              (with `committed_fence` once effect.commit lands)
    open_skills               admitted skill.runs without a completing effect

A `journal.snapshot` record carries, per run, the summary of the records it
archived; the fold seeds the state from it, so a compacted journal replays
like the full one.
"""

from protocol import (
    EFFECT_COMMIT, EFFECT_EXECUTED, EFFECT_SUPERSEDED, INTENT_ADMITTED,
    INTENT_DENIED, INTENT_PROPOSED, JOURNAL_SNAPSHOT, MODEL_TURN,
    RUN_FINISHED, RUN_PARKED, RUN_STARTED,
)

# the parts of the state that describe work left dangling mid-flight
DANGLING_KEYS = ("trailing_turn", "pending_intent",
                 "admitted_not_executed", "open_skills")


def new_state() -> dict:
    return {"started": None, "finished": None, "model_turns": 0,
            "cumulative_tokens": 0, "effects": 0, "trailing_turn": None,
            "pending_intent": None, "admitted_not_executed": None,
            "open_skills": []}


def _tokens(usage) -> int:
    usage = usage if isinstance(usage, dict) else {}
    return int(usage.get("input_tokens") or 0) \
        + int(usage.get("output_tokens") or 0)


def _step(state: dict, rtype: str, payload: dict) -> None:
    """Apply one record of this run to its state."""
    if rtype == RUN_STARTED:
        state["started"] = {"type": rtype, "payload": payload}
        state["trailing_turn"] = None
    elif rtype == RUN_FINISHED:
        state["finished"] = {"type": rtype, "payload": payload}
        state["trailing_turn"] = None
    elif rtype == MODEL_TURN:
        state["model_turns"] += 1
        state["cumulative_tokens"] += _tokens(payload.get("usage"))
        state["trailing_turn"] = {"index": payload.get("index"),
                                  "response": payload.get("response")}
    elif rtype == INTENT_PROPOSED:
        state["pending_intent"] = payload
        state["trailing_turn"] = None
    elif rtype == INTENT_ADMITTED:
        proposed = state["pending_intent"] or {}
        admitted_intent = proposed.get("intent")
        state["admitted_not_executed"] = {
            "intent_id": payload.get("intent_id"),
            "intent": admitted_intent,
        }
        if isinstance(admitted_intent, dict) and \
                admitted_intent.get("kind") == "skill.run":
            # open until its own completing effect record lands
            state["open_skills"].append({
                "intent_id": payload.get("intent_id"),
                "intent": admitted_intent})
        state["pending_intent"] = None
        state["trailing_turn"] = None
    elif rtype == INTENT_DENIED:
        state["pending_intent"] = None
        state["trailing_turn"] = None
    elif rtype == EFFECT_EXECUTED:
        state["admitted_not_executed"] = None
        state["trailing_turn"] = None
        state["effects"] += 1
        receipt = payload.get("receipt") or {}
        if not receipt.get("__waiting__"):
            # a skill's completing effect closes it (a waiting receipt
            # means it is suspended on an inner approval)
            state["open_skills"] = [
                s for s in state["open_skills"]
                if s.get("intent_id") != payload.get("intent_id")]
    elif rtype == EFFECT_COMMIT:
        # SPEC v3: the durable promise for the dangling effect — resume
        # consults it (fencing), replay just records it
        admitted = state["admitted_not_executed"]
        if admitted is not None and \
                payload.get("intent_id") == admitted.get("intent_id"):
            admitted["committed_fence"] = payload.get("fence")
    elif rtype == EFFECT_SUPERSEDED:
        state["admitted_not_executed"] = None
        state["pending_intent"] = None
        state["trailing_turn"] = None
    elif rtype == RUN_PARKED:
        # the wait IS the effect: resuming continues with the next turn
        # and the wait intent is never re-executed
        state["admitted_not_executed"] = None
        state["pending_intent"] = None
        state["trailing_turn"] = None
    else:
        state["trailing_turn"] = None


def fold(records, run_id=None) -> dict:
    """Fold records (oldest first) into resume state.

    run_id=None -> {run_id: state} for every run the records mention;
    a run_id -> that run's state (a fresh one if the records never
    mention it)."""
    states = {}
    for rec in records:
        rtype = rec.get("type")
        payload = rec.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        if rtype == JOURNAL_SNAPSHOT:
            archived = payload.get("archived")
            for rid, summary in (archived.items()
                                 if isinstance(archived, dict) else ()):
                if run_id is not None and rid != run_id:
                    continue
                if rid in states:
                    continue  # only the leading snapshot seeds a run
                seeded = state_from_summary(summary)
                if seeded is not None:
                    states[rid] = seeded
            continue
        rid = payload.get("run_id")
        if rid is None or (run_id is not None and rid != run_id):
            continue
        _step(states.setdefault(rid, new_state()), rtype, payload)
    if run_id is not None:
        return states.get(run_id) or new_state()
    return states


def summary_of(state: dict) -> dict:
    """The JSON form of a state, as carried in a snapshot's `archived` map
    (record envelopes are dropped: a resume only needs the payloads)."""
    summary = {"model_turns": int(state.get("model_turns") or 0),
               "tokens": int(state.get("cumulative_tokens") or 0),
               "effects": int(state.get("effects") or 0)}
    for key in ("started", "finished"):
        record = state.get(key)
        if record and isinstance(record.get("payload"), dict):
            summary[key] = record["payload"]
    dangling = {key: state[key] for key in DANGLING_KEYS if state.get(key)}
    if dangling:
        summary["dangling"] = dangling
    return summary


def state_from_summary(summary) -> dict:
    """Inverse of summary_of (None when the summary says nothing)."""
    if not isinstance(summary, dict):
        return None
    state = new_state()
    started = summary.get("started")
    if isinstance(started, dict):
        state["started"] = {"type": RUN_STARTED, "payload": started}
    finished = summary.get("finished")
    if isinstance(finished, dict):
        state["finished"] = {"type": RUN_FINISHED, "payload": finished}
    state["model_turns"] = int(summary.get("model_turns") or 0)
    state["cumulative_tokens"] = int(summary.get("tokens") or 0)
    state["effects"] = int(summary.get("effects") or 0)
    dangling = summary.get("dangling")
    if isinstance(dangling, dict):
        for key in DANGLING_KEYS:
            if dangling.get(key):
                state[key] = dangling[key]
        if not isinstance(state.get("open_skills"), list):
            state["open_skills"] = []
    if not (state["started"] or state["finished"] or state["model_turns"]
            or state["effects"] or any(state[k] for k in DANGLING_KEYS)):
        return None
    return state


def summaries(records) -> dict:
    """{run_id: summary} for every run the records say something about."""
    out = {}
    for run_id, state in fold(records).items():
        summary = summary_of(state)
        if summary_of(new_state()) != summary:
            out[run_id] = summary
    return out
