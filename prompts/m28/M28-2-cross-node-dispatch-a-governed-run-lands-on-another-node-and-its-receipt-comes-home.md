# M28-2 — cross-node-dispatch-a-governed-run-lands-on-another-node-and-its-receipt-comes-home

## Context
Read `PROGRESS.md`, `src/dispatch.py`, `src/scheduler.py`,
`prompts/m28/README.md`.

## Scope
Implement the M28-2 feature described in `prompts/m28/README.md`: a run
may be dispatched to a peer node over the file-based job queue; the peer
executes it under ITS OWN capabilities and monitor (the dispatch carries
the goal and a capability ceiling only), and the originating node
receives the outcome as a journaled receipt referencing the remote run.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
