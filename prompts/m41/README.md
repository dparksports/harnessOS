# harnessOS Milestone 41 — Prompt Chain (the dependency graph)

Five work orders (M41-0 … M41-4). Thesis: **every artifact knows what
it was built from — the lineage becomes a queryable DAG with cycle
detection, dependency closures, and impact analysis.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M41-0 | The DAG: lineage edges as a queryable graph | — |
| M41-1 | Cycle detection and topological order | M41-0 |
| M41-2 | Closures: dependencies and dependents, transitively | M41-0 |
| M41-3 | The CLI: `harness deps <name> [--dependents] [--tree]` | M41-2 |
| M41-4 | Close-out: docs, release v2026.10.5.2, all demos green | all |
