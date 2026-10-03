# M28-0 — node-identity-every-project-names-itself-peers-are-known

## Context
Read `PROGRESS.md`, `src/scheduler.py`, `prompts/m28/README.md`.

## Scope
Implement the M28-0 feature described in `prompts/m28/README.md`: a node
manifest (`node.json`: id, name, started-at, head pointer) written per
runs directory and refreshed on use; a Fleet registry (fleet.json) that
lists known peer nodes; identity is journaled, never hardcoded.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
