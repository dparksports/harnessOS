# M28-4 — the-fleet-demo-two-nodes-gossip-a-dispatched-run-one-merged-audit

## Context
Read `PROGRESS.md`, `prompts/m28/README.md`, `demo/`.

## Scope
Implement the M28-4 feature described in `prompts/m28/README.md`: a demo
where two nodes announce themselves, exchange a fact via gossip, node A
dispatches a governed run to node B (executed under B's own monitor),
the receipt returns home, and `fleet.merge` renders one auditable
timeline over both nodes' journals.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
