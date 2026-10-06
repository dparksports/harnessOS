# M39-1 — foreach-expansion-a-step-fans-out-over-a-param-list

## Context
Read `PROGRESS.md`, `src/scheduler.py`, `prompts/m39/README.md`.

## Scope
Implement the M39-1 feature described in `prompts/m39/README.md`: a
manifest step may declare `foreach: <param>` (the param must be a list
input) with `as: <name>` — the intents are expanded once per item,
substituting `{{<name>}}`, in list order, journaled in the plan.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
