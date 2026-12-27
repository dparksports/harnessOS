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
# Handle bodies live in this directory INSIDE the run workspace. It is the
# effector's store: agents read handles, they never write the store.
ARTIFACT_DIR = "artifacts"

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

# Model-subsystem record types (M3)
REGISTRY_PUBLISHED = "registry.published"
TRAIN_STARTED = "train.started"
TRAIN_EPOCH = "train.epoch"
TRAIN_CHECKPOINT = "train.checkpoint"
TRAIN_FINISHED = "train.finished"

# Experience/learning record types (M4)
RUN_FORKED = "run.forked"

# Believe-pipe record types (M5)
CLAIM_OBSERVED = "claim.observed"
CLAIM_VERDICT = "claim.verdict"
INTENT_ASKED = "intent.asked"
RUN_WAITING = "run.waiting"
DECISION_HUMAN = "decision.human"

# Platform record types (M6)
GRANT_GRANTED = "grant.granted"
GRANT_REVOKED = "grant.revoked"

# Fast-path record types (M7)
RUN_REPLAYED = "run.replayed"
QUOTA_EXCEEDED = "quota.exceeded"
SCHED_PREEMPTED = "sched.preempted"

# Operations record types (M8)
JOURNAL_SNAPSHOT = "journal.snapshot"
JOURNAL_MIGRATED = "journal.migrated"

NEGOTIATION_PROPOSED = "negotiation.proposed"
NEGOTIATION_ACCEPTED = "negotiation.accepted"
NEGOTIATION_REJECTED = "negotiation.rejected"
AGENT_MESSAGE = "agent.message"

# Time record types (M23): schedules, triggers, parked runs
SCHEDULE_CREATED = "schedule.created"
SCHEDULE_FIRED = "schedule.fired"
SCHEDULE_DELETED = "schedule.deleted"
TRIGGER_CREATED = "trigger.created"
TRIGGER_FIRED = "trigger.fired"
TRIGGER_CURSOR = "trigger.cursor"
RUN_PARKED = "run.parked"

# Fleet record types (M28): cross-node dispatch
DISPATCH_SENT = "dispatch.sent"
DISPATCH_RECEIVED = "dispatch.received"

# Network record types (M33): the listening OS
API_REJECTED = "api.rejected"

# Engine record types (M39): conditional plans
WORKFLOW_PLAN = "workflow.plan"

# Edge-profile record types (SPEC v3, M51)
EFFECT_COMMIT = "effect.commit"        # durable fence before a non-idempotent effect
EFFECT_SUPERSEDED = "effect.superseded"  # committed fence, no receipt: never re-execute
NODE_MODE = "node.mode"                # the degradation ladder transition
UPDATE_APPLIED = "update.applied"      # A/B slot flip (self-update as an effect)
UPDATE_ROLLED_BACK = "update.rolled_back"

# Lifecycle record types (M42 + review): the trash ledger is append-only —
# aging is a record, never a rewrite of the ledger itself
ARTIFACT_TRASHED = "artifact.trashed"    # content moved to recoverable trash
ARTIFACT_RESTORED = "artifact.restored"  # content moved back from trash
TRASH_PURGED = "trash.purged"            # aged trash entries forgotten

# Always-on record types (review)
WEBHOOK_NONCE = "webhook.nonce"          # an accepted webhook delivery (replay guard)
WATCH_ERROR = "watch.error"              # an isolated watch-loop failure

RECORD_TYPES = frozenset({
    RUN_STARTED, RUN_RESUMED, RUN_SPAWNED, MODEL_TURN,
    INTENT_PROPOSED, INTENT_ADMITTED, INTENT_DENIED,
    EFFECT_EXECUTED, RUN_FINISHED,
    SCHED_ENQUEUED, SCHED_DEQUEUED, SCHED_COMPLETED,
    REGISTRY_PUBLISHED, TRAIN_STARTED, TRAIN_EPOCH, TRAIN_CHECKPOINT,
    TRAIN_FINISHED, RUN_FORKED,
    CLAIM_OBSERVED, CLAIM_VERDICT, INTENT_ASKED, RUN_WAITING, DECISION_HUMAN,
    GRANT_GRANTED, GRANT_REVOKED, RUN_REPLAYED, QUOTA_EXCEEDED,
    JOURNAL_SNAPSHOT, JOURNAL_MIGRATED, SCHED_PREEMPTED,
    NEGOTIATION_PROPOSED, NEGOTIATION_ACCEPTED, NEGOTIATION_REJECTED,
    AGENT_MESSAGE,
    SCHEDULE_CREATED, SCHEDULE_FIRED, SCHEDULE_DELETED,
    TRIGGER_CREATED, TRIGGER_FIRED, TRIGGER_CURSOR, RUN_PARKED,
    DISPATCH_SENT, DISPATCH_RECEIVED, API_REJECTED, WORKFLOW_PLAN,
    EFFECT_COMMIT, EFFECT_SUPERSEDED, NODE_MODE,
    UPDATE_APPLIED, UPDATE_ROLLED_BACK,
    ARTIFACT_TRASHED, ARTIFACT_RESTORED, TRASH_PURGED,
    WEBHOOK_NONCE, WATCH_ERROR,
})

# Run ids become directory names, approval file names and lineage keys —
# they must be plain names (no separators, no traversal), like path
# components.
_RUN_ID = __import__("re").compile(r"[A-Za-z0-9._@ +{}\[\]-]+\Z")


def valid_run_id(run_id) -> bool:
    """True for a plain, traversal-free run id (fork sources, submit ids)."""
    return isinstance(run_id, str) and bool(run_id) and len(run_id) <= 128 \
        and not run_id.startswith(".") and bool(_RUN_ID.match(run_id))


def claim_id(source_kind: str, source_ref: str, content: str) -> str:
    """Content address of an observation: provenance is part of the identity —
    the same bytes from a different source are a different claim."""
    digest = hashlib.sha256(canonicalize({
        "source_kind": source_kind, "source_ref": source_ref,
        "content": content})).hexdigest()
    return f"sha256:{digest}"

INTENT_KINDS = frozenset({
    "write_file", "read_file", "list_dir", "run_command", "fetch_url",
    "spawn_run", "train.start", "train.finetune", "eval.run", "model.infer",
    "model.route", "memory.recall", "skill.run", "run.fork",
    "package.install", "model.merge", "agent.negotiate", "agent.message",
    "run.wait",
    # SPEC v3 (edge profile)
    "device.command", "device.read", "update.apply",
})


def _plain_str(intent, field) -> bool:
    return isinstance(intent.get(field), str) and bool(intent.get(field))


def _count(value) -> bool:
    """A non-negative integer (bools are not counts)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def validate_intent(intent) -> None:
    """Shape-check any intent kind (used by the model response parser AND
    by the agent loop before proposing — a malformed intent is denied on
    the record rather than reaching the effector)."""
    if not isinstance(intent, dict):
        raise ValueError("intent must be an object")
    kind = intent.get("kind")
    if kind not in INTENT_KINDS:
        raise ValueError(f"unknown intent kind: {kind!r}")
    if kind in ("write_file", "read_file"):
        if not _plain_str(intent, "path"):
            raise ValueError(f"{kind} requires a non-empty path")
    if kind == "write_file" and "content" in intent and \
            not isinstance(intent["content"], str):
        raise ValueError("write_file content must be a string")
    if kind == "read_file":
        for field in ("offset", "length"):
            if field in intent and intent[field] is not None and \
                    not _count(intent[field]):
                raise ValueError(f"read_file {field} must be a non-negative "
                                 f"integer")
    if kind == "list_dir" and "path" in intent and \
            not isinstance(intent["path"], str):
        raise ValueError("list_dir path must be a string")
    if kind == "run_command":
        argv = intent.get("argv")
        if not isinstance(argv, list) or not argv or \
                not all(isinstance(a, str) for a in argv):
            raise ValueError("run_command requires a non-empty argv of strings")
    if kind == "fetch_url":
        if not isinstance(intent.get("url"), str) or not intent.get("url"):
            raise ValueError("fetch_url requires a url")
    if kind == "spawn_run":
        if not _plain_str(intent, "child_goal"):
            raise ValueError("spawn_run requires child_goal")
        if not isinstance(intent.get("child_capabilities"), dict):
            raise ValueError("spawn_run requires child_capabilities")
        if "child_steps" in intent and not isinstance(intent["child_steps"], list):
            raise ValueError("spawn_run child_steps must be a list")
        if intent.get("child_max_total_tokens") is not None and \
                not _count(intent["child_max_total_tokens"]):
            raise ValueError("spawn_run child_max_total_tokens must be a "
                             "non-negative integer")
    if kind in ("train.start", "train.finetune"):
        if not _plain_str(intent, "dataset_name"):
            raise ValueError(f"{kind} requires dataset_name")
        # the effector reads exactly these names — require them explicitly
        if kind == "train.start" and not _plain_str(intent, "model_name"):
            raise ValueError("train.start requires model_name")
        if kind == "train.finetune" and (not _plain_str(intent, "adapter_name")
                                         or not _plain_str(intent,
                                                           "parent_name")):
            raise ValueError("train.finetune requires adapter_name and "
                             "parent_name")
    if kind == "train.start" and not isinstance(intent.get("spec"), dict):
        raise ValueError("train.start requires a spec object")
    if kind == "train.finetune" and \
            not isinstance(intent.get("suite_name"), str):
        raise ValueError("train.finetune requires suite_name")
    if kind == "eval.run":
        for field in ("model_name", "suite_name"):
            if not _plain_str(intent, field):
                raise ValueError(f"eval.run requires {field}")
    if kind in ("model.infer", "model.route"):
        if "x" not in intent:
            raise ValueError(f"{kind} requires x")
        name_field = "model_name" if kind == "model.infer" else "router_name"
        if not _plain_str(intent, name_field):
            raise ValueError(f"{kind} requires {name_field}")
        x = intent["x"]
        values = x if isinstance(x, list) else [x]
        if not values or not all(isinstance(v, (int, float))
                                 and not isinstance(v, bool) for v in values):
            raise ValueError(f"{kind} requires a numeric x")
    if kind == "memory.recall":
        if not _plain_str(intent, "query"):
            raise ValueError("memory.recall requires a query")
    if kind == "skill.run":
        if not _plain_str(intent, "skill_name"):
            raise ValueError("skill.run requires skill_name")
        if not isinstance(intent.get("params"), dict):
            raise ValueError("skill.run requires a params object")
    if kind == "run.fork":
        if not _plain_str(intent, "source_run_id"):
            raise ValueError("run.fork requires source_run_id")
        if not valid_run_id(intent["source_run_id"]):
            # the id names a directory under runs/ — never a path
            raise ValueError("run.fork source_run_id must be a plain run id")
        if not isinstance(intent.get("from_seq"), int) or \
                isinstance(intent.get("from_seq"), bool):
            raise ValueError("run.fork requires an integer from_seq")
    if kind == "package.install" and not isinstance(intent.get("package"),
                                                    dict):
        raise ValueError("package.install requires a package object")
    if kind == "agent.negotiate":
        for field in ("target_agent", "task_description"):
            if not _plain_str(intent, field):
                raise ValueError(f"agent.negotiate requires {field}")
    if kind == "agent.message":
        for field in ("target_agent", "message"):
            if not _plain_str(intent, field):
                raise ValueError(f"agent.message requires {field}")
    if kind == "run.wait":
        if not _plain_str(intent, "event"):
            raise ValueError("run.wait requires a non-empty event name")
    if kind == "model.merge":
        # exactly what the effector reads: merged_name and >= 2 adapters are
        # required; suite_name (the gate) and weights are optional
        if not _plain_str(intent, "merged_name"):
            raise ValueError("model.merge requires merged_name")
        adapters = intent.get("adapter_names")
        if not isinstance(adapters, list) or len(adapters) < 2 or \
                not all(isinstance(a, str) and a for a in adapters):
            raise ValueError("model.merge requires >= 2 adapter_names")
        if "suite_name" in intent and intent["suite_name"] is not None and \
                not _plain_str(intent, "suite_name"):
            raise ValueError("model.merge suite_name must be a non-empty string")
        weights = intent.get("weights", [1.0 / len(adapters)] * len(adapters))
        if not isinstance(weights, list) or len(weights) != len(adapters) or \
                not all(isinstance(w, (int, float))
                        and not isinstance(w, bool) for w in weights) or \
                sum(weights) == 0:
            raise ValueError("model.merge weights must be one number per "
                             "adapter and sum to a non-zero total")
    if kind == "device.command":
        for field in ("device", "command"):
            if not _plain_str(intent, field):
                raise ValueError(f"device.command requires {field}")
        if not isinstance(intent.get("args"), dict):
            raise ValueError("device.command requires an args object")
    if kind == "device.read":
        for field in ("device", "reading"):
            if not _plain_str(intent, field):
                raise ValueError(f"device.read requires {field}")
    if kind == "update.apply":
        manifest = intent.get("manifest")
        if not isinstance(manifest, dict) or \
                not isinstance(manifest.get("version"), str) or \
                not manifest.get("version"):
            raise ValueError("update.apply requires a manifest with version")


def substitute_params(value, params: dict):
    """Render `{{name}}` placeholders STRUCTURALLY: substitution happens on
    parsed strings, never on serialized text, so a value containing quotes,
    backslashes or newlines cannot restructure or break the document.
    Lists and dicts are copied; other values pass through."""
    params = params or {}
    if isinstance(value, str):
        for key, val in params.items():
            value = value.replace("{{%s}}" % key, str(val))
        return value
    if isinstance(value, list):
        return [substitute_params(v, params) for v in value]
    if isinstance(value, dict):
        return {k: substitute_params(v, params) for k, v in value.items()}
    return value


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


# --- M22-4: secrets discipline ------------------------------------------
# Secret-shaped strings never enter the journal: Ledger.append redacts
# payloads on write. The heuristic is deliberately conservative — it
# matches well-known credential SHAPES and secret FIELD names, not
# arbitrary long strings. It is a safety net, not a guarantee: credentials
# belong in the environment, never in intents.
#
# Review fix: `sk-` is anchored to the start of a token. Unanchored, it
# rewrote ordinary names in the journal of record (`risk-assessment` ->
# `ri[REDACTED]`), so the journaled intent no longer matched what ran.

import re as _re

_SECRET_VALUE_PATTERN = (
    r"(?<![A-Za-z0-9_\-])sk-[A-Za-z0-9_-]{12,}"                 # OpenAI-style
    r"|Bearer\s+[A-Za-z0-9._~+/=-]{12,}"                      # bearer tokens
    r"|AKIA[0-9A-Z]{16}"                                      # AWS key ids
    r"|AIza[0-9A-Za-z_-]{35}"                                 # Google API keys
    r"|gh[pousr]_[A-Za-z0-9]{36,}"                            # GitHub tokens
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"                          # Slack tokens
    r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"  # JWTs
)
_SECRET_VALUE_RE = _re.compile(_SECRET_VALUE_PATTERN)
REDACTED = "[REDACTED]"
# Field-name stems (compared without `-`, `_`, spaces, case; matched as a
# suffix so `OPENAI_API_KEY`, `x-api-key`, `access_token` all count).
SECRET_FIELD_NAMES = {"apikey", "authorization", "token", "secret",
                      "password", "passwd", "bearer", "credential",
                      "credentials", "privatekey", "signingkey",
                      "sessionkey"}
_SECRET_ENV_STEMS = ("apikey", "token", "secret", "password", "passwd",
                     "credential", "privatekey", "signingkey",
                     "authorization", "accesskey", "sessionkey")


def _normalize_name(name: str) -> str:
    return _re.sub(r"[\-_\s.]", "", str(name)).lower()


def is_secret_field(key) -> bool:
    """True for a payload key whose value is a credential by name."""
    if not isinstance(key, str):
        return False
    return any(_normalize_name(key).endswith(stem)
               for stem in SECRET_FIELD_NAMES)


def is_secret_env_name(name: str) -> bool:
    """True for an environment variable that carries a credential — the
    effector strips these from the environment of governed subprocesses."""
    normalized = _normalize_name(name)
    return any(stem in normalized for stem in _SECRET_ENV_STEMS)


def _scrub(text: str) -> str:
    return _SECRET_VALUE_RE.sub(REDACTED, text)


def redact(obj):
    """Deep-copy obj with secret-shaped values replaced by [REDACTED].
    Structurally innocent values pass through unchanged."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if is_secret_field(k) and isinstance(v, str):
                out[k] = REDACTED
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return _scrub(obj)
    return obj


def contains_secret(obj) -> bool:
    """True when redact() would alter `obj` — i.e. it carries a secret-
    shaped value. The agent loop refuses such intents: an effect must never
    run from an intent the journal cannot record faithfully."""
    return redact(obj) != obj
