# M43-3-the-demo

## Context
Read `PROGRESS.md`, `prompts/m43/README.md`.

## Scope
Implement the M43-3 feature described in `prompts/m43/README.md`: a demo where two runs of the same workflow produce different workspaces and the diff shows exactly what changed.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
