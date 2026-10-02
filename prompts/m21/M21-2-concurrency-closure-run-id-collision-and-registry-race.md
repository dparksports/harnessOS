# M21-2 — concurrency-closure-run-id-collision-and-registry-race

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` (O3, O10), `prompts/m21/README.md`.

## Scope
Implement the M21-2 feature described in `prompts/m21/README.md`: eliminate
the concurrent workflow id collision (O3) and make cross-instance registry
writes race-free or explicitly serialized (O10), each with a regression
test that fails without the fix.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
