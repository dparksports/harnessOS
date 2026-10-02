# M22-3 — model-merging-verified-merged-artifacts-pass-gates

## Context
Read `PROGRESS.md`, `src/effector.py` (model.merge), `prompts/m22/README.md`.

## Scope
Implement the M22-3 feature described in `prompts/m22/README.md`: model
merging is exercised through the full pipeline — two verified bases,
merged via `model.merge`, the merged artifact gated by an eval suite and
usable by inference — with tests covering success, gate failure, and
parent immutability.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
