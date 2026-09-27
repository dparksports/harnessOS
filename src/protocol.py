"""harnessOS protocol primitives — frozen by P0 (see SPEC.md).

Envelope validation, canonicalization, and hashing only. No I/O here.
"""

import hashlib
import json

PROTOCOL_VERSION = 1
GENESIS_PREV = "0" * 64

# Record types
RUN_STARTED = "run.started"
RUN_RESUMED = "run.resumed"
MODEL_TURN = "model.turn"
INTENT_PROPOSED = "intent.proposed"
INTENT_ADMITTED = "intent.admitted"
INTENT_DENIED = "intent.denied"
EFFECT_EXECUTED = "effect.executed"
RUN_FINISHED = "run.finished"

RECORD_TYPES = frozenset({
    RUN_STARTED, RUN_RESUMED, MODEL_TURN,
    INTENT_PROPOSED, INTENT_ADMITTED, INTENT_DENIED,
    EFFECT_EXECUTED, RUN_FINISHED,
})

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
