# M34-1 — the-trace-query-trace-follow-reconstructs-the-causal-tree

## Context
Read `PROGRESS.md`, `prompts/m34/README.md`.

## Scope
Implement the M34-1 feature described in `prompts/m34/README.md`: a pure
`trace.py` with `follow(records, trace_id)` — scans run journals and the
system journal, reconstructs the causal tree (root, children, remote
legs), and returns the tree with each node's outcome. Pure, total, and
readable from disk only.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
