# M38-1 — budget-artifacts-declared-ceilings-enforced-at-admission

## Context
Read `PROGRESS.md`, `src/monitor.py`, `prompts/m38/README.md`.

## Scope
Implement the M38-1 feature described in `prompts/m38/README.md`: a
`budget` registry artifact (per-name spend ceilings in tokens and cost);
the scheduler checks the current project spend against the budget
before admission and denies over-budget runs on the record (budget
denials name the artifact and the numbers).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
