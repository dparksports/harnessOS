# M39-2 — the-journaled-plan-the-resolved-step-list-is-recorded-before-execution

## Context
Read `PROGRESS.md`, `prompts/m39/README.md`.

## Scope
Implement the M39-2 feature described in `prompts/m39/README.md`: when a
workflow's manifest uses conditions or expansion, the resolved step
list is journaled (workflow.plan record) before the run starts — the
audit trail shows exactly which steps ran and why.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
