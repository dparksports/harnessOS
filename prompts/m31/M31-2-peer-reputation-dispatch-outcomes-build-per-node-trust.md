# M31-2 — peer-reputation-dispatch-outcomes-build-per-node-trust

## Context
Read `PROGRESS.md`, `src/scheduler.py` (agent_reputation),
`src/fleet.py`, `prompts/m31/README.md`.

## Scope
Implement the M31-2 feature described in `prompts/m31/README.md`:
`peer_reputation(records)` builds per-node trust from dispatch receipts
(finished/failed ratios, volume); dispatchers may set a minimum
reputation for peers; reputation is derived from the ledger only.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
