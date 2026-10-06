# M42-0-reachability-roots-and-lineage-reachability

## Context
Read `PROGRESS.md`, `src/deps.py`, `prompts/m42/README.md`.

## Scope
Implement the M42-0 feature described in `prompts/m42/README.md`: `gc_plan(registry, pins)` — roots are pinned names plus budget, policy, agent, and attestation artifacts; everything the lineage DAG reaches from a root is kept; the rest is collectable.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
