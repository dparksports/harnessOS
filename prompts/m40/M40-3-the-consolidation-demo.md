# M40-3 — the-consolidation-demo

## Context
Read `PROGRESS.md`, `prompts/m40/README.md`, `demo/`.

## Scope
Implement the M40-3 feature described in `prompts/m40/README.md`:
`demo/consolidation_demo.py` — init a project, run work, then
`harness selfcheck` green; a corrupted journal makes selfcheck fail
with exit 2 naming the file; restore and re-run green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
