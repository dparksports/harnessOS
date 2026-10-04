# M37-2 — server-crash-drills

## Context
Read `PROGRESS.md`, `src/server.py`, `prompts/m33/README.md`.

## Scope
Implement the M37-2 feature described in `prompts/m37/README.md`: kill
the HTTP listener after a run has been submitted but before its outcome
is returned — the client's request errors, but the run still exists in
the ledger, and `GET /v1/runs/<id>` (or the journal) tells the truth
after restart. No lost runs, no phantom outcomes.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
