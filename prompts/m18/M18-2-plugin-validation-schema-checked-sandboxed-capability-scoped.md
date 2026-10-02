# M18-2 — plugin-validation-schema-checked-sandboxed-capability-scoped

## Context
Read `PROGRESS.md`, `SPEC.md` (v18 additions), `prompts/m18/README.md`.

## Scope
Implement the M18-2 feature described in `prompts/m18/README.md`.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
The kernel (monitor + ledger) is never modified by a plugin.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
