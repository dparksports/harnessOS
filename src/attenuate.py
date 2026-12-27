"""Capability attenuation by budget, not wall time (SPEC v3, M51).

A partitioned edge node has no trusted clock — NTP is exactly what is
down, and a local clock can be rolled back. It always has its ledger.
Delegated grants are therefore bounded by quantities the node measures
itself and journals: effects executed and tokens spent. Wall-clock bounds
may be checked at reconciliation, never enforced locally.

A grant rides the capabilities:

    "grant": {"max_effects": 10, "max_tokens": 20000}

and the caller injects journal-derived usage as `_usage` (underscore keys
are private — they never enter run.started). The monitor consults both,
stays pure: usage is data in, decision out.
"""

from protocol import EFFECT_EXECUTED, JOURNAL_SNAPSHOT, MODEL_TURN

ESCALATION = "capability escalation denied"


def narrow_capabilities(grantor, requested) -> tuple:
    """One narrowing rule for every delegation boundary (review fix —
    spawn_run, run_workflow and fleet dispatch each re-implemented this
    with different holes). Pure. Returns (narrowed, reason): `reason` is
    '' when the request stays inside the grant.

    A delegated capability may only shrink. Every key the delegate asks
    for must be held by the grantor, and must narrow by type:

        list    -> a subset of the grantor's list
        bool    -> True only where the grantor holds True
        number  -> a ceiling no higher than the grantor's
        other   -> inherited verbatim (dicts and names have no "subset")

    A key the grantor does not hold can only be delegated as nothing (an
    empty list, False, 0, None). Any other request for an unheld key, a
    type mismatch, and underscore-prefixed private state (`_usage`,
    `_devices`, ...) are escalation. `allow_spawn` is never delegable;
    `grant` is left to child_grant_ok, which needs the grantor's
    journal-derived usage."""
    if not isinstance(requested, dict):
        return {}, f"{ESCALATION}: capabilities must be an object"
    grantor = grantor if isinstance(grantor, dict) else {}
    narrowed = {}
    for key, value in requested.items():
        if not isinstance(key, str) or key.startswith("_"):
            return {}, f"{ESCALATION}: {key!r} is not a delegable capability"
        if key == "allow_spawn":
            if value:
                return {}, ESCALATION
            continue
        have = grantor.get(key)
        # The rule is typed by what is REQUESTED: an empty list, a False
        # or a zero grants nothing, so it narrows any grantor — including
        # one that does not hold the key at all.
        if isinstance(value, list):
            have_list = have if isinstance(have, list) else []
            if not _subset(value, have_list):
                return {}, ESCALATION
            narrowed[key] = list(value)
        elif isinstance(value, bool):
            if value and have is not True:
                return {}, ESCALATION
            narrowed[key] = bool(value)
        elif isinstance(value, (int, float)):
            ceiling = have if isinstance(have, (int, float)) \
                and not isinstance(have, bool) else 0
            if value < 0 or value > ceiling:
                return {}, f"{ESCALATION}: {key!r} may not exceed the grantor's"
            narrowed[key] = value
        elif key == "grant" and not isinstance(have, dict):
            # the grantor is unbudgeted: a child grant only restricts
            narrowed[key] = value
        elif key not in grantor:
            if value is None:
                narrowed[key] = None
                continue
            return {}, f"{ESCALATION}: {key!r} is not held by the grantor"
        elif value != have:
            # dicts and names have no "subset": inherited verbatim or not
            # at all
            return {}, (f"{ESCALATION}: {key!r} may only be inherited "
                        f"unchanged")
        else:
            narrowed[key] = value
    return narrowed, ""


def _subset(requested: list, have: list) -> bool:
    """Multiset-free containment that tolerates unhashable members."""
    try:
        return set(map(_freeze, requested)) <= set(map(_freeze, have))
    except TypeError:
        return False


def _freeze(value):
    if isinstance(value, (dict, list)):
        return ("json", __import__("json").dumps(value, sort_keys=True,
                                                 default=str))
    return value


def remaining_grant(grant: dict, usage: dict) -> dict:
    """The part of `grant` not yet spent — what a delegated child may
    inherit when it declares no grant of its own (review fix: a child
    without a grant used to ride unbudgeted)."""
    if not isinstance(grant, dict):
        return None
    usage = usage or {}
    out = {}
    if grant.get("max_effects") is not None:
        out["max_effects"] = max(0, int(grant["max_effects"])
                                 - int(usage.get("effects") or 0))
    if grant.get("max_tokens") is not None:
        out["max_tokens"] = max(0, int(grant["max_tokens"])
                                - int(usage.get("tokens") or 0))
    return out or None


def usage_from_records(records, run_id: str = None) -> dict:
    """Derive {"effects": n, "tokens": t} from the journal — the only
    source of truth. Scope to a run when given (a spawn's child budget is
    measured in the child's journal). A `journal.snapshot` record carries
    the usage of the records it archived, so compaction cannot reset a
    budget."""
    effects = 0
    tokens = 0
    for rec in records:
        payload = rec.get("payload", {})
        if rec["type"] == JOURNAL_SNAPSHOT:
            archived = payload.get("archived") or {}
            for rid, count in (archived.get("effects") or {}).items():
                if run_id is None or rid == run_id:
                    effects += int(count or 0)
            for rid, count in (archived.get("tokens") or {}).items():
                if run_id is None or rid == run_id:
                    tokens += int(count or 0)
            continue
        if run_id is not None and payload.get("run_id") != run_id:
            continue
        if rec["type"] == EFFECT_EXECUTED:
            effects += 1
        elif rec["type"] == MODEL_TURN:
            usage = payload.get("usage") or {}
            tokens += int(usage.get("input_tokens") or 0) \
                + int(usage.get("output_tokens") or 0)
    return {"effects": effects, "tokens": tokens}


def check_grant(grant: dict, usage: dict) -> str:
    """'' when the grant covers the usage, else the denial reason. Called
    BEFORE admitting the next effect — the projected effect is 1."""
    if not isinstance(grant, dict):
        return "grant must be an object"
    usage = usage or {}
    projected_effects = int(usage.get("effects") or 0) + 1
    max_effects = grant.get("max_effects")
    if max_effects is not None:
        try:
            if projected_effects > int(max_effects):
                return (f"grant exhausted: effects {projected_effects - 1}/"
                        f"{int(max_effects)} used, no headroom for another")
        except (TypeError, ValueError):
            return "grant.max_effects must be an integer"
    max_tokens = grant.get("max_tokens")
    if max_tokens is not None:
        try:
            if int(usage.get("tokens") or 0) > int(max_tokens):
                return (f"grant exhausted: tokens {int(usage.get('tokens'))}"
                        f"/{int(max_tokens)} over budget")
        except (TypeError, ValueError):
            return "grant.max_tokens must be an integer"
    return ""


def child_grant_ok(parent_grant: dict, parent_usage: dict,
                   child_grant) -> str:
    """Spawn-time narrowing: a child's grant must fit inside what the
    parent has left. Children without a grant ride unbudgeted (v1
    behavior) — a grant, once given, may only shrink."""
    if child_grant is None:
        return ""
    if not isinstance(child_grant, dict):
        return "child grant must be an object"
    usage = parent_usage or {}
    remaining_effects = None
    remaining_tokens = None
    if parent_grant.get("max_effects") is not None:
        remaining_effects = int(parent_grant["max_effects"]) \
            - int(usage.get("effects") or 0)
    if parent_grant.get("max_tokens") is not None:
        remaining_tokens = int(parent_grant["max_tokens"]) \
            - int(usage.get("tokens") or 0)
    if child_grant.get("max_effects") is not None:
        if remaining_effects is None:
            pass  # parent unbudgeted in effects: nothing to shrink against
        elif int(child_grant["max_effects"]) > remaining_effects:
            return (f"child grant escalation denied: child max_effects "
                    f"{child_grant['max_effects']} > parent remaining "
                    f"{remaining_effects}")
    if child_grant.get("max_tokens") is not None:
        if remaining_tokens is None:
            pass
        elif int(child_grant["max_tokens"]) > remaining_tokens:
            return (f"child grant escalation denied: child max_tokens "
                    f"{child_grant['max_tokens']} > parent remaining "
                    f"{remaining_tokens}")
    return ""
