# M29-0 — journal-fuzzing-mutations-are-detected-or-repaired-never-silent

## Context
Read `PROGRESS.md`, `src/ledger.py`, `prompts/m29/README.md`.

## Scope
Implement the M29-0 feature described in `prompts/m29/README.md`: a
deterministic fuzzer that mutates valid journals (byte flips, truncations,
line splices, record injections) and asserts every mutation is detected
by `verify_chain`/load or repaired as a torn tail — silent acceptance of
a corrupted chain is the one forbidden outcome. Seeded, so failures
reproduce.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
