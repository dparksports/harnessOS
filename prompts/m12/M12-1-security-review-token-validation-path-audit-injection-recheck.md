# M12-1 — security-review-token-validation-path-audit-injection-recheck

## Context
Read `PROGRESS.md`, `SPEC.md` (v12 additions from prior prompts in this
chain), `prompts/m12/README.md`, and `docs/HANDOFF.md`.

## Scope
Implement the M12-1 feature described in `prompts/m12/README.md`.

Follow the established five-field pattern.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
Read-only operations must be read-only.

## Acceptance
```
bash scripts/test.sh   # all tests green
```

## Guardrails
No new features. Update `PROGRESS.md`.
