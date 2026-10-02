# M23-0 — the-scheduler-clock-journaled-cron-style-schedules

## Context
Read `PROGRESS.md`, `SPEC.md`, `src/scheduler.py`, `prompts/m23/README.md`.

## Scope
Implement the M23-0 feature described in `prompts/m23/README.md`: schedules
are ledger records (`schedule.created`, `schedule.fired`, `schedule.deleted`)
with a simple cron-style expression (minute/hour/day-of-month/month/
day-of-week subset is enough); a ScheduleRunner fires due schedules as
regular governed runs. A schedule cannot exceed the capabilities recorded
at creation time.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
