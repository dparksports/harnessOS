# M43-1-the-diff-added-removed-changed-between-two-run-workspaces

## Context
Read `PROGRESS.md`, `prompts/m43/README.md`.

## Scope
Implement the M43-1 feature described in `prompts/m43/README.md`: `ws_diff(a, b)` — added (in b not a), removed (in a not b), changed (same path, different hash).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
