# M23-1 — event-triggers-journal-file-webhook-events-wake-runs

## Context
Read `PROGRESS.md`, `src/webhooks.py`, `prompts/m23/README.md`.

## Scope
Implement the M23-1 feature described in `prompts/m23/README.md`: a
trigger registry (`trigger.created`, `trigger.fired`) that wakes a run on
a new matching journal record, a file appearing in a watched directory,
or a webhook delivery. Trigger payloads are passed as run params; trigger
matching is journaled even when no run fires (quiet evidence).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
