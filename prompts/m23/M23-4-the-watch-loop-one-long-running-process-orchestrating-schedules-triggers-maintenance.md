# M23-4 — the-watch-loop-one-long-running-process-orchestrating-schedules-triggers-maintenance

## Context
Read `PROGRESS.md`, `src/auto.py` (maintenance_cycle),
`prompts/m23/README.md`.

## Scope
Implement the M23-4 feature described in `prompts/m23/README.md`: a
`WatchLoop` (src/watch.py) that in one pass fires due schedules, checks
triggers, resumes parked runs whose events fired, and periodically runs
the maintenance cycle; the loop is restart-safe (all state is the ledger)
and exposes a stop() for clean shutdown.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
