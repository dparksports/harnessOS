# M22-4 — secrets-discipline-env-based-credentials-journal-redaction

## Context
Read `PROGRESS.md`, `SPEC.md`, `src/model.py`, `src/ledger.py`,
`prompts/m22/README.md`.

## Scope
Implement the M22-4 feature described in `prompts/m22/README.md`: model
credentials come from environment variables only; a redaction pass keeps
secret-shaped strings (keys, bearer tokens) out of journal payloads; a
test proves a key that leaks into a turn payload is redacted on write.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
