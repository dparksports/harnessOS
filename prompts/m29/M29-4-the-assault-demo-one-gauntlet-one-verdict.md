# M29-4 — the-assault-demo-one-gauntlet-one-verdict

## Context
Read `PROGRESS.md`, `prompts/m29/README.md`, `demo/`.

## Scope
Implement the M29-4 feature described in `prompts/m29/README.md`:
`demo/assault.py` — the gauntlet as one demo: fuzz the journal, throw
hostile intents at the monitor, run the boundary gauntlet, and finish
with a compact soak; it prints the counts (mutations caught, intents
decided, hostiles contained, appends verified) and ASSAULT DEMO: PASS
— or names the breach and fails.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
