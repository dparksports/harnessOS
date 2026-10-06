# M39-3 — check-coverage-validated-pre-run

## Context
Read `PROGRESS.md`, `src/manifest.py`, `prompts/m39/README.md`.

## Scope
Implement the M39-3 feature described in `prompts/m39/README.md`:
check_coverage validates conditional and expanded manifests — a `when`
referencing an undeclared param, a `foreach` over a non-list input, or
an expansion whose inner intents would be denied is rejected before any
run exists.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
