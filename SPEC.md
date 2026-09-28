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

## Tooling (added by v0.2 V0)

Everything runs through the project virtualenv: `.venv/bin/python` — never the
system interpreter. `bash scripts/test.sh` is the single acceptance entry point.
Dependencies only via pinned `requirements.txt` (`requests==2.32.3` was the
first). `.venv/` is gitignored.

## v2 capability model (SPEC v2 — additive, V1)

`capabilities = {"allow_commands": [...], "allow_read_paths": [...],
"allow_domains": [...], "allow_spawn": false}`

- `allow_read_paths`: absolute directories an absolute-path `read_file`/`list_dir`
  may touch (workspace-relative reads need no grant).
- `allow_domains`: hosts (`host` = ports 80/443, or `host:port`) a `fetch_url`
  may touch. Private/loopback/link-local hosts are denied **unless** an
  explicit entry matches — an explicit capability grant wins (fixtures need
  127.0.0.1).
- `allow_spawn`: gates the `spawn_run` intent (M1-2). Never inherited by children.

## New intents (SPEC v2 — additive, V1)

- `read_file {path, offset?, length?}` — ranged read; workspace-relative by
  default, absolute only under `allow_read_paths`.
- `list_dir {path?}` — sorted entries with sizes.
- `fetch_url {url}` — HTTP/HTTPS GET, 10s timeout, body capped at 1 MB
  (over-cap → error receipt).

The monitor stays a pure function: URL parsing and private-range checks are
computation, not I/O.

## Pass-by-reference and the context budget (SPEC v2 — V2)

Constants: `INLINE_LIMIT = 2048`, `PREVIEW_CHARS = 256` (in `src/protocol.py`).
Any tool body (file reads, fetch bodies) at or under `INLINE_LIMIT` stays
inline in its receipt; larger bodies are stored whole under `artifacts/` and
the receipt carries a **handle**: `{ref, bytes, preview, truncated: true}`.
Stream outputs (`run_command` stdout/stderr) always land in artifacts (M0
behavior) and carry previews. The **journal is never truncated** — the limits
govern what enters the model context, not what is recorded.

`src/context.py` — context manager v0: `build_context(records, goal,
capabilities, budget=8192)` assembles the model's working set: pinned goal and
capabilities first, then newest-first journal lines (results before history),
handle-based results as `ref + preview`. Never exceeds the byte budget.
`model.turn` payloads carry the assembled `context` (additive field).

## The real model seam and budgets (SPEC v2 — V3)

`OpenAICompatModel` speaks any OpenAI-compatible `/chat/completions` endpoint,
configured via env (`HARNESSOS_MODEL_BASE_URL`, `HARNESSOS_MODEL_API_KEY`,
`HARNESSOS_MODEL_NAME`). The system prompt instructs the model to respond only
with `{"kind": "intent", ...}` or `{"kind": "final", "answer": ...}`;
`parse_model_response` strips fences, validates against the intent schema, and
allows **one** repair retry before returning a final error answer. No test
performs a live call to a non-localhost address; API keys are never journaled.

Budgets (separate from capabilities): `{max_turns: 20, max_total_tokens?}`.
`model.turn` payloads carry `usage: {input_tokens, output_tokens}` — API usage
when the provider reports it, else the deterministic estimate `ceil(chars/4)`.
The loop checks the projected total **before each turn**; a run over budget
finishes with `budget exhausted` (turns) / `budget exhausted` (tokens). A run
that exhausts its budget is descheduled, not warned. Because a turn's output
is unknown until it completes, the journaled total may overshoot the budget by
at most the final turn's actual usage.

## Claim scope (SPEC v9, M9-0)

Claims cover observations the run did **not** author: `fetch_url` bodies and
external `read_file` content. `run_command` stdout is **excluded by
design**: the process executed inside the sandbox under an admitted,
capability-checked intent — its output is the product of granted authority,
not an external observation. The execution itself is fully journaled
(argv, exit code, output artifact references). If a future backend executes
outside the sandbox, its outputs become claims.

## Language choice (recorded decision)

Stdlib-only Python 3.9 for Milestone 0: the only toolchain on the machine, zero
dependencies for the TCB. The wire format above is language-neutral; the TCB can
be rewritten in Rust later without changing this document.
