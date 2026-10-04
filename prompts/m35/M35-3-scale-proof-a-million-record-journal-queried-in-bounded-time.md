# M35-3 — scale-proof-a-million-record-journal-queried-in-bounded-time

## Context
Read `PROGRESS.md`, `prompts/m35/README.md`.

## Scope
Implement the M35-3 feature described in `prompts/m35/README.md`: a
scale test that builds a very large journal (a generated fixture), builds
the index once, and asserts indexed queries answer in bounded time with
exact results (sampled for correctness against a linear scan).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
