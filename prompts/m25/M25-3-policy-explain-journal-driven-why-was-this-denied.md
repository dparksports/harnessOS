# M25-3 — policy-explain-journal-driven-why-was-this-denied

## Context
Read `PROGRESS.md`, `src/agent.py`, `prompts/m25/README.md`.

## Scope
Implement the M25-3 feature described in `prompts/m25/README.md`: a pure
`explain_decision(records, run_id, intent_id)` that reconstructs a
decision from the journal — the proposed intent, the matched policy rule
or default branch, the capability state, and the outcome — so any denial
in any ledger can be answered with a why.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
