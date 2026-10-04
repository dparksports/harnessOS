# M34-3 — trace-attribution-latency-and-cost-per-segment

## Context
Read `PROGRESS.md`, `src/story.py`, `prompts/m34/README.md`.

## Scope
Implement the M34-3 feature described in `prompts/m34/README.md`: each
trace segment carries wall-clock duration (first to last record) and
its token/cost totals, so a trace answers not just WHO did what but
WHAT each branch cost and how long it took.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
