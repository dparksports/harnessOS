# M35-4 — the-scale-demo

## Context
Read `PROGRESS.md`, `prompts/m35/README.md`, `demo/`.

## Scope
Implement the M35-4 feature described in `prompts/m35/README.md`: a demo
that generates a large journal, builds the index, runs a battery of
queries (type, run, time slice, trace, payload match), prints the
timings and result counts, and verifies the index artifact.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
