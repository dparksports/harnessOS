# M25-0 — policy-packs-declarative-rules-as-registry-artifacts

## Context
Read `PROGRESS.md`, `SPEC.md`, `src/monitor.py`, `src/registry.py`,
`prompts/m25/README.md`.

## Scope
Implement the M25-0 feature described in `prompts/m25/README.md`: a new
`policy` artifact kind whose content declares rules — deny/ask/admit
overrides matched on intent kind and payload predicates, budgets, and
quiet hours — with a pure `evaluate_policy(rules, intent)` function and
registry publication.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
