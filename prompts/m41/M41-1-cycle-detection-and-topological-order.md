# M41-1-cycle-detection-and-topological-order

## Context
Read `PROGRESS.md`, `prompts/m41/README.md`.

## Scope
Implement the M41-1 feature described in `prompts/m41/README.md`: `detect_cycles` and `topological_order` on the artifact graph; content addressing prevents real cycles but the checker guards the invariant anyway.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
