# M31-3 — the-fleet-loop-watch-cycles-distill-locally-and-gossip-fleet-wide

## Context
Read `PROGRESS.md`, `src/watch.py`, `src/auto.py`, `prompts/m31/README.md`.

## Scope
Implement the M31-3 feature described in `prompts/m31/README.md`: the
WatchLoop's maintenance cycle gains a gossip phase — newly distilled
skills and newly verified facts are published to the federation, and
peer arrivals are re-verified and imported, making the fleet learn
continuously and safely.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
