# M41-0-the-dag-lineage-edges-as-a-queryable-graph

## Context
Read `PROGRESS.md`, `src/registry.py`, `prompts/m41/README.md`.

## Scope
Implement the M41-0 feature described in `prompts/m41/README.md`: `src/deps.py` — build a DAG from registry lineage (name -> parent names), pure and total.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
