# M21-4 — policy-cleanup-train-intent-budget-coverage-assert-stable-decision

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` (O7, O8), `prompts/m21/README.md`.

## Scope
Implement the M21-4 feature described in `prompts/m21/README.md`: train
intents must be budget-checked at manifest coverage time (O7); decide
`assert_stable` — wire it into production context assembly or remove it —
and record the decision (O8).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
