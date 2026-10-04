# M32-1 — the-scenario-harness-agents-prove-themselves-before-verification

## Context
Read `PROGRESS.md`, `src/manifest.py` (check_coverage), `src/monitor.py`,
`prompts/m32/README.md`.

## Scope
Implement the M32-1 feature described in `prompts/m32/README.md`: agent
artifacts carry scenarios ({inputs, expect: finished|denied|parked,
contains?}); running the scenario suite executes each case as a real
governed run (sandboxed, zero grants beyond the declaration) and asserts
the outcome — an agent whose scenarios fail cannot be verified or
deployed, like policy packs and models before it.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
