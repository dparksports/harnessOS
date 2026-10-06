# M39-4 — the-engine-demo

## Context
Read `PROGRESS.md`, `prompts/m39/README.md`, `demo/`.

## Scope
Implement the M39-4 feature described in `prompts/m39/README.md`: a demo
where one manifest serves three input shapes — the `when` branch taken,
skipped, and a `foreach` fan-out — with the journaled plan showing the
resolved steps for each.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
