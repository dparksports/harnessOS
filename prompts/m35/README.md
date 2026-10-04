# harnessOS Milestone 35 — Prompt Chain (the indexed ledger)

Six work orders (M35-0 … M35-5). Thesis: **the ledger stays queryable
at a million records — indexes are derived artifacts, queries are
journaled commands, and the readable/fleet/trace surfaces keep their
semantics at scale.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M35-0 | The query engine: `query(records, filters)` — by type, run, time range, trace, payload match | — |
| M35-1 | Derived indexes: query accelerators built and verified as artifacts | M35-0 |
| M35-2 | The query CLI: `harness journal query` with structured filters | M35-1 |
| M35-3 | Scale proof: a million-record journal queried in bounded time | M35-1 |
| M35-4 | The scale demo | M35-3 |
| M35-5 | Close-out: docs, release v3.5.0, all demos green | all |
