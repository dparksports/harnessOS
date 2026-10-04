# M37-1 — watch-loop-crash-drills

## Context
Read `PROGRESS.md`, `src/watch.py`, `prompts/m37/README.md`.

## Scope
Implement the M37-1 feature described in `prompts/m37/README.md`: kill
the WatchLoop after a schedule fires but before its run drains, and
after a trigger fires but before its run starts — the rebuilt loop
completes both, once each (schedule slots and trigger refs stay
idempotent).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
