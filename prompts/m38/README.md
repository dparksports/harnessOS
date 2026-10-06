# harnessOS Milestone 38 — Prompt Chain (the budget economy)

Six work orders (M38-0 … M38-5). Thesis: **money and tokens are first-
class ledger citizens — every run's spend is derivable, every project
has an enforceable budget, and forecasts come from the journal's own
trends.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M38-0 | The spend ledger: per-run and per-project cost aggregation from journals | — |
| M38-1 | Budget artifacts: declared ceilings per project/agent, enforced at admission | M38-0 |
| M38-2 | The forecast: trend-based spend projection from recent runs | M38-0 |
| M38-3 | The money CLI: `harness spend`, `harness budget set/ls`, forecast | M38-1–2 |
| M38-4 | The economy demo: budgets enforced on the record, forecast printed | M38-3 |
| M38-5 | Close-out: docs, release v3.9.0, all demos green | all |
