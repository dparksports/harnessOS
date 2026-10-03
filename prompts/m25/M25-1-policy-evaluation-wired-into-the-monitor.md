# M25-1 — policy-evaluation-wired-into-the-monitor

## Context
Read `PROGRESS.md`, `src/monitor.py`, `src/scheduler.py`,
`prompts/m25/README.md`.

## Scope
Implement the M25-1 feature described in `prompts/m25/README.md`: runs may
reference a verified policy pack (`policy_pack` capability); the monitor
consults the pack's rules before its default logic — pack denies and asks
win, pack admits fall through to the default checks (defense in depth).
Unverified packs are ignored with a journaled reason.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
