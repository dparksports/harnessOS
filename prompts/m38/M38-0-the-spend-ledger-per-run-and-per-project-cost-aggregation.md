# M38-0 — the-spend-ledger-per-run-and-per-project-cost-aggregation

## Context
Read `PROGRESS.md`, `src/trace.py`, `prompts/m38/README.md`.

## Scope
Implement the M38-0 feature described in `prompts/m38/README.md`: a pure
`spend.py` — `run_spend(records)` (tokens, cost, by-run) and
`project_spend(runs_dir)` (aggregated across all run journals, by
agent/version when the run came from one).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
