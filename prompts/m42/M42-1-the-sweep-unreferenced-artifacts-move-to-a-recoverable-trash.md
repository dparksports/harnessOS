# M42-1-the-sweep-unreferenced-artifacts-move-to-a-recoverable-trash

## Context
Read `PROGRESS.md`, `prompts/m42/README.md`.

## Scope
Implement the M42-1 feature described in `prompts/m42/README.md`: `sweep(registry, plan, commit=False)` — dry-run by default (returns what WOULD move); with commit, collected artifacts move to a trash directory, never deleted.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
