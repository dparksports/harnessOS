# harnessOS Protocol — v1 (frozen by P0)

Language-neutral protocol specification. Implementations are disposable; this
document is the contract. Reference implementation: `src/protocol.py` (Python 3.9,
stdlib only).

## Journal envelope

The journal is a JSON Lines file, one record per line, **append-only**. Every
record has exactly these fields:

| Field | Type | Meaning |
|---|---|---|
| `v` | int | Protocol version, currently `1` |
| `seq` | int | 0-based position in the journal |
| `ts` | str | ISO-8601 UTC timestamp (`+00:00` suffix) |
| `type` | str | One of the record types below |
| `payload` | object | Type-specific payload |
| `prev` | str | Hex sha256 of the previous record; genesis = 64 zeros |
| `hash` | str | Hex sha256 of this record (see hash rule) |

## Canonicalization

`canonicalize(value)` = UTF-8 JSON encoding with **recursively sorted object
keys**, separators `,` and `:`, no spaces, `ensure_ascii=false`. This is the byte
string that gets hashed.

## Hash rule

```
hash = sha256( canonicalize({v, seq, ts, type, payload, prev}) )
```

`prev` of the first record ("genesis") is `"0" * 64`. `verify_chain` checks, for
every record: envelope validity, `seq` numbering, `prev` linkage, and hash
recomputation. An append that returns is durable (`fsync` before return).

## Record types

| Type | Payload fields |
|---|---|
| `run.started` | `run_id`, `goal`, `capabilities` |
| `run.resumed` | `run_id`, `from_seq` (last durable seq before restart) |
| `model.turn` | `run_id`, `index` (0-based turn counter), `response` |
| `intent.proposed` | `run_id`, `intent_id`, `intent` |
| `intent.admitted` | `run_id`, `intent_id`, `capability`, `reason` |
| `intent.denied` | `run_id`, `intent_id`, `reason` |
| `effect.executed` | `run_id`, `intent_id`, `receipt` |
| `run.finished` | `run_id`, `answer` |

`intent_id` is deterministic: `intent-<model turn index + 1>`.

## Capability model

`capabilities = { "allow_commands": [program, ...] }` — the programs an
`run_command` intent may execute. File writes are grantable via the run
workspace root (any relative path inside it).

## Intents

- `write_file`: `{"kind": "write_file", "path": <relative path>, "content": str}`
- `run_command`: `{"kind": "run_command", "argv": [str, ...]}`

## Monitor decision procedure (pure function)

`decide(intent, capabilities)` returns
`{"decision": "admit", "capability": str, "reason": str}` or
`{"decision": "deny", "reason": str}`:

1. `write_file`: deny empty paths, absolute paths, or paths with `..` segments;
   otherwise admit with capability `workspace-root`.
2. `run_command`: deny empty/malformed `argv`; admit iff `argv[0]` is in
   `allow_commands` (capability `command:<program>`).
3. Anything else: deny with reason `unknown intent kind`.

Denied decisions are decisions too — they are journaled like admissions.

## Resume semantics

On restart the agent replays the journal and reprocesses dangling work:
an `intent.proposed` with no decision is decided and journaled; an
`intent.admitted` with no `effect.executed` is **re-executed** (at-least-once
effects — effectors must be safe to re-run). Effects are not guaranteed
exactly-once in v1.

## Determinism rules

Canned-model runs use a **logical clock** (`base epoch + seq * 1000 ms`) and a
fixed run ID, so two full runs produce **byte-identical journals**. Wall-clock
time is used only when a real (non-canned) model is configured.

## Language choice (recorded decision)

Stdlib-only Python 3.9 for Milestone 0: the only toolchain on the machine, zero
dependencies for the TCB. The wire format above is language-neutral; the TCB can
be rewritten in Rust later without changing this document.
