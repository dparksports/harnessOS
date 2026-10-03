# M26-0 — durable-trigger-cursors-per-trigger-position-in-the-ledger

## Context
Read `PROGRESS.md`, `src/triggers.py`, `docs/AUDIT.md` (limitation 3),
`prompts/m26/README.md`.

## Scope
Implement the M26-0 feature described in `prompts/m26/README.md`: journal
triggers persist their scan position (`trigger.cursor` record) so records
that arrive while the process is down fire on the next start — closing
the documented gap; file/webhook behavior unchanged.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
