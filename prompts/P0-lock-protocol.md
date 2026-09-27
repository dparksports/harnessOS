# P0 — Lock the protocol

## Context
Read `PROGRESS.md` and `SPEC.md` if they exist (they may not — this is the first
prompt). The repo is otherwise empty. Assume nothing else.

## Scope
Create the project skeleton and **lock the protocol**. Deliverables:

1. `SPEC.md` — the protocol document. It must define, language-neutrally:
   - **Journal envelope**: `{v, seq, ts, type, payload, prev, hash}` — JSON Lines,
     one record per line, append-only.
   - **Canonicalization**: JSON with recursively sorted keys, separators `,`/`:`,
     UTF-8 — the byte string that gets hashed.
   - **Hash rule**: `hash = sha256(canonicalize({v, seq, ts, type, payload, prev}))`;
     `prev` = previous record's `hash`; genesis `prev` = 64 zeros.
   - **Record types** (table): `run.started {run_id, goal, capabilities}`,
     `run.resumed {run_id, from_seq}`, `model.turn {run_id, index, response}`,
     `intent.proposed {run_id, intent_id, intent}`,
     `intent.admitted {run_id, intent_id, capability, reason}`,
     `intent.denied {run_id, intent_id, reason}`,
     `effect.executed {run_id, intent_id, receipt}`,
     `run.finished {run_id, answer}`.
   - **Capability model**: `{allow_commands: [str]}`; intents are `write_file`
     `{path, content}` (relative to the run workspace, no absolute paths, no `..`)
     and `run_command` `{argv: [str]}` (argv[0] must be in `allow_commands`).
   - **Monitor decision procedure** (pure function, one paragraph).
   - **Determinism rules**: canned-model runs use a logical clock
     (base epoch + seq*1000 ms) and fixed run IDs.
2. `src/protocol.py` — dataclasses/constants for record types and intents, plus:
   - `canonicalize(value) -> bytes`
   - `record_hash(record_dict) -> hex str`
   - `validate_record(record_dict)` — raises on any envelope violation
     (missing/extra fields, wrong types, bad seq/prev shape).
3. `test/test_protocol.py` — a sample record validates; tampering with any field
   changes its hash.
4. `PROGRESS.md` — build journal with P0 status and what shipped.

## Contract
This prompt *creates* the contract. Once P0 acceptance passes, `SPEC.md` is frozen
for P1–P6.

## Acceptance
```
python3 -m unittest discover -s test -v   # all pass, including test_protocol
```

## Guardrails
Stdlib only. No behavior beyond schemas (no I/O code yet). Update `PROGRESS.md`.
