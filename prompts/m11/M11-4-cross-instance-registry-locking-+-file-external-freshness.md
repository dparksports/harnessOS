# M11-4 — Cross-instance registry locking + file-external freshness

## Context
Read `PROGRESS.md`, `SPEC.md` (v11 additions from prior prompts in this
chain), `prompts/m11/README.md`, and `docs/AUDIT.md`.

## Scope
Implement the M11-4 feature described in `prompts/m11/README.md`:
Cross-instance registry locking + file-external freshness.

Follow the established five-field pattern: Context (read the journal),
Scope (exactly one component with file list), Contract (what must not
change), Acceptance (executable commands that must exit 0), Guardrails
(what is explicitly out of scope).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
Network features use localhost fixtures in tests. Auth tokens never enter
journals.

## Acceptance
```
bash scripts/test.sh   # all tests green
```

## Guardrails
Update `PROGRESS.md` and `docs/AUDIT.md` (mark items closed).
