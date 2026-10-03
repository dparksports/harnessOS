# M24-4 — operations-serve-schedule-watch-backup-restore

## Context
Read `PROGRESS.md`, `src/server.py`, `src/schedules.py`, `src/watch.py`,
`src/backup.py`, `prompts/m24/README.md`.

## Scope
Implement the M24-4 feature described in `prompts/m24/README.md`:
`harness serve <workflow>` (port, grants, auth token flags),
`harness schedule add|ls|rm` (cron subset, capabilities recorded at
creation), `harness watch` (runs the M23 WatchLoop until Ctrl-C, clean
stop), and `harness backup|restore`.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
