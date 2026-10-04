# M35-0 — the-query-engine-query-filters

## Context
Read `PROGRESS.md`, `src/ledger.py`, `prompts/m35/README.md`.

## Scope
Implement the M35-0 feature described in `prompts/m35/README.md`: a pure
`query(records, type=?, run_id=?, since=?, until=?, trace=?, payload_has=?)
-> list` combinator with composable filters and a count mode.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
