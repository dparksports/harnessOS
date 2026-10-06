# M38-2 — the-forecast-trend-based-spend-projection

## Context
Read `PROGRESS.md`, `prompts/m38/README.md`.

## Scope
Implement the M38-2 feature described in `prompts/m38/README.md`:
`forecast(spend_by_run, horizon=N)` — a linear projection of the
recent trend over the next N runs, with the projection marked as an
estimate, never a fact.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
