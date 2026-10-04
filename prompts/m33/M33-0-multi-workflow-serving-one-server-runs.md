# M33-0 — multi-workflow-serving-one-server-runs

## Context
Read `PROGRESS.md`, `src/server.py`, `prompts/m33/README.md`.

## Scope
Implement the M33-0 feature described in `prompts/m33/README.md`:
`serve_many(runs_dir, port, ...)` serves every registered workflow from
one listener — `POST /run/<name>` routes to the named workflow under
its caller grants; `GET /workflows` lists them; unknown names 404 on
the record. The single-workflow `serve()` stays for compatibility.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
