# M37-0 — the-drill-harness-scripted-component-kills-with-journal-state-assertions

## Context
Read `PROGRESS.md`, `src/chaos.py`, `prompts/m37/README.md`.

## Scope
Implement the M37-0 feature described in `prompts/m37/README.md`: a
drill harness that runs a component to a chosen journal state, kills it
in place, rebuilds it, and asserts the rebuilt system completes the
interrupted work with no lost or duplicated effects — the M8 semantics
lifted from runs to components.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
