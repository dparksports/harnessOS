# M37-3 — peer-crash-drills

## Context
Read `PROGRESS.md`, `src/fleet.py`, `src/dispatch.py`,
`prompts/m37/README.md`.

## Scope
Implement the M37-3 feature described in `prompts/m37/README.md`: kill
the peer between claim and complete — the job returns to the pending
queue (or is redelivered), a second worker finishes it, and the
originating node journals exactly one receipt. Dispatch survives the
peer's worst moment.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
