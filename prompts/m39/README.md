# harnessOS Milestone 39 — Prompt Chain (the conditional engine)

Six work orders (M39-0 … M39-5). Thesis: **workflow manifests stop
being straight-line scripts — steps can be conditional on declared
inputs and can expand over lists, with the expansion itself journaled
as part of the plan.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M39-0 | `when` conditions: steps included only when a declared param matches | — |
| M39-1 | `foreach` expansion: a step fans out over a param list, one intent set per item | M39-0 |
| M39-2 | The journaled plan: the resolved step list is recorded before execution | M39-0 |
| M39-3 | check_coverage coverage: conditions and expansions validated pre-run | M39-1 |
| M39-4 | The engine demo | M39-2 |
| M39-5 | Close-out: docs, release v2026.10.5, all demos green | all |
