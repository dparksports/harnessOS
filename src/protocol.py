"""harnessOS protocol primitives — frozen by P0 (see SPEC.md).

Envelope validation, canonicalization, and hashing only. No I/O here.
"""

import hashlib
import json

PROTOCOL_VERSION = 1
GENESIS_PREV = "0" * 64

# Pass-by-reference thresholds (SPEC v2, V2). The journal is never truncated —
# these govern what enters the model context, not what is recorded.
INLINE_LIMIT = 2048   # bodies at or under this stay inline in receipts
PREVIEW_CHARS = 256   # handle-based bodies expose this many chars as preview

# Record types
RUN_STARTED = "run.started"
RUN_RESUMED = "run.resumed"
RUN_SPAWNED = "run.spawned"
MODEL_TURN = "model.turn"
INTENT_PROPOSED = "intent.proposed"
INTENT_ADMITTED = "intent.admitted"
INTENT_DENIED = "intent.denied"
EFFECT_EXECUTED = "effect.executed"
RUN_FINISHED = "run.finished"

# System-journal record types (the scheduler's own ledger — same envelope)
SCHED_ENQUEUED = "sched.enqueued"
SCHED_DEQUEUED = "sched.dequeued"
SCHED_COMPLETED = "sched.completed"

RECORD_TYPES = frozenset({
    RUN_STARTED, RUN_RESUMED, RUN_SPAWNED, MODEL_TURN,
    INTENT_PROPOSED, INTENT_ADMITTED, INTENT_DENIED,
    EFFECT_EXECUTED, RUN_FINISHED,
    SCHED_ENQUEUED, SCHED_DEQUEUED, SCHED_COMPLETED,
})

INTENT_KINDS = frozenset({
    "write_file", "read_file", "list_dir", "run_command", "fetch_url",
    "spawn_run",
})


def validate_intent(intent) -> None:
    """Shape-check any intent kind (used by the model response parser)."""
    if not isinstance(intent, dict):
        raise ValueError("intent must be an object")
    kind = intent.get("kind")
    if kind not in INTENT_KINDS:
        raise ValueError(f"unknown intent kind: {kind!r}")
    if kind in ("write_file", "read_file"):
        if not isinstance(intent.get("path"), str) or not intent.get("path"):
            raise ValueError(f"{kind} requires a non-empty path")
    if kind == "run_command":
        argv = intent.get("argv")
        if not isinstance(argv, list) or not argv or \
                not all(isinstance(a, str) for a in argv):
            raise ValueError("run_command requires a non-empty argv of strings")
    if kind == "fetch_url":
        if not isinstance(intent.get("url"), str) or not intent.get("url"):
            raise ValueError("fetch_url requires a url")
    if kind == "spawn_run":
        if not isinstance(intent.get("child_goal"), str) or \
                not intent.get("child_goal"):
            raise ValueError("spawn_run requires child_goal")
        if not isinstance(intent.get("child_capabilities"), dict):
            raise ValueError("spawn_run requires child_capabilities")


ENVELOPE_FIELDS = frozenset({"v", "seq", "ts", "type", "payload", "prev", "hash"})


def canonicalize(value) -> bytes:
    """UTF-8 JSON with recursively sorted keys, compact separators."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def record_hash(record: dict) -> str:
    body = {k: record[k] for k in ("v", "seq", "ts", "type", "payload", "prev")}
    return hashlib.sha256(canonicalize(body)).hexdigest()


def _is_hex64(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and \
        all(c in "0123456789abcdef" for c in value)


def validate_record(record) -> None:
    """Raise ValueError on any envelope violation (shape only; chain
    verification recomputes hashes)."""
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    fields = set(record)
    missing = ENVELOPE_FIELDS - fields
    if missing:
        raise ValueError(f"missing envelope fields: {sorted(missing)}")
    extra = fields - ENVELOPE_FIELDS
    if extra:
        raise ValueError(f"unknown envelope fields: {sorted(extra)}")
    if record["v"] != PROTOCOL_VERSION:
        raise ValueError(f"unsupported protocol version: {record['v']!r}")
    if not isinstance(record["seq"], int) or isinstance(record["seq"], bool) \
            or record["seq"] < 0:
        raise ValueError("seq must be a non-negative integer")
    if not isinstance(record["ts"], str) or not record["ts"]:
        raise ValueError("ts must be a non-empty string")
    if record["type"] not in RECORD_TYPES:
        raise ValueError(f"unknown record type: {record['type']!r}")
    if not isinstance(record["payload"], dict):
        raise ValueError("payload must be an object")
    if not _is_hex64(record["prev"]):
        raise ValueError("prev must be 64 hex chars")
    if not _is_hex64(record["hash"]):
        raise ValueError("hash must be 64 hex chars")
