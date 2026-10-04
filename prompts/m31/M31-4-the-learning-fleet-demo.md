# M31-4 — the-learning-fleet-demo

## Context
Read `PROGRESS.md`, `prompts/m31/README.md`, `demo/`.

## Scope
Implement the M31-4 feature described in `prompts/m31/README.md`: a demo
where node alpha discovers a skill from repeated work, gossips it with
provenance, node beta re-verifies and imports it, uses it to finish work
faster, and the reputation ledger reflects beta's successful dispatches.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
