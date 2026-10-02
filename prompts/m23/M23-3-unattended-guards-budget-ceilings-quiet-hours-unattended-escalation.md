# M23-3 — unattended-guards-budget-ceilings-quiet-hours-unattended-escalation

## Context
Read `PROGRESS.md`, `src/scheduler.py` (quotas), `src/agent.py` (ask
queue), `prompts/m23/README.md`.

## Scope
Implement the M23-3 feature described in `prompts/m23/README.md`: when a
run is started by a schedule or trigger (unattended), the monitor's `ask`
decisions cannot block on the human queue indefinitely — unattended runs
record the ask and DENY by default (fail-closed), unless the operator
pre-approved the intent kind. Quiet hours optionally suppress firing
entirely. Guard decisions are journaled.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
