# M21-0 — the-audit-sweep-regenerate-the-open-defect-register-from-code

## Context
Read `PROGRESS.md`, `docs/AUDIT.md`, `prompts/m21/README.md`.

## Scope
Implement the M21-0 feature described in `prompts/m21/README.md`: re-derive
the open-defect register by inspecting the current code (not memory), and
rewrite `docs/AUDIT.md` as a numbered register with id, severity, file:line
evidence, and status (open / fixed-in-M21 / waived).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
