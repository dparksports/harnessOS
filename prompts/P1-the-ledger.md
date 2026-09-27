# P1 — The ledger

## Context
Read `PROGRESS.md` and `SPEC.md`. P0 is complete: `src/protocol.py` provides
`canonicalize`, `record_hash`, `validate_record`, and the record-type constants.
Build against them; do not modify them.

## Scope
Implement `src/ledger.py`:

- `class Ledger` with `open(path)`, `append(type, payload) -> record`, `close()`.
- Append writes one JSON line and calls `os.fsync` before returning — an append
  that returns is durable.
- On `open()`: load existing records, tolerate a torn trailing line (crash
  mid-write) by truncating to the last good offset with a warning, then
  `verify_chain` — refuse to append to an invalid journal.
- `verify_chain(records) -> None` (raises `ChainError` with the offending seq on:
  bad seq numbering, broken `prev` link, hash mismatch).
- Resume cursor: `len(records)` — the number of durable records.
- Injected clock: `Ledger(path, clock=fn)`; default is wall-clock ISO-8601 UTC.

Tests in `test/test_ledger.py`:
1. Genesis: first record's `prev` is 64 zeros; chain verifies.
2. Append 1,000 records; chain verifies.
3. Flip one byte inside one record's payload on disk; reload → `ChainError`.
4. Crash simulation: append record A, close; reopen (new instance), append B;
   chain verifies and B.prev == A.hash.
5. Torn tail: append a partial line manually; reopen truncates it and appends fine.

## Contract
Frozen: journal envelope, canonicalization, hash rule (SPEC.md, `src/protocol.py`).

## Acceptance
```
python3 -m unittest discover -s test -v   # all pass, including test_ledger
```

## Guardrails
Stdlib only. Ledger stays append-only — no update or delete paths. The ledger
knows nothing about intents, capabilities, or agents. Update `PROGRESS.md`.
