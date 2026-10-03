# M28-1 — the-fleet-timeline-per-node-journals-merge-into-one-auditable-view

## Context
Read `PROGRESS.md`, `src/ledger.py`, `prompts/m28/README.md`.

## Scope
Implement the M28-1 feature described in `prompts/m28/README.md`:
`fleet.merge(nodes)` produces one merged timeline — per-node chains are
verified in place (never rewritten), and the merged view interleaves
records by timestamp annotated with their node, so a cross-node story
reads as one story while every chain stays independently verifiable.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
