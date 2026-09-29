# M13-5 — integration-full-distributed-system-under-stress

## Context
Read `PROGRESS.md`, `SPEC.md` (v13 additions), `prompts/m13/README.md`.

## Scope
Implement the M13-5 feature described in `prompts/m13/README.md`.

Follow the established five-field pattern: Context, Scope, Contract,
Acceptance, Guardrails.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
Network features use localhost fixtures in tests. Auth tokens never enter
journals.

## Acceptance
```
bash scripts/test.sh   # all tests green
```

## Guardrails
Update `PROGRESS.md`.
