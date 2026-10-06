# harnessOS Milestone 42 — Prompt Chain (the garbage collector)

Five work orders (M42-0 … M42-4). Thesis: **nothing is deleted until the
graph says so — unreferenced artifacts are marked by lineage reachability
and swept only into a recoverable trash, with dry-run as the default.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M42-0 | Reachability: roots are pinned artifacts + everything the DAG reaches | — |
| M42-1 | The sweep: unreferenced artifacts move to a recoverable trash | M42-0 |
| M42-2 | The CLI: `harness gc [--commit] [--pin name]` | M42-1 |
| M42-3 | The gc demo | M42-2 |
| M42-4 | Close-out: release v2026.10.5.3, all demos green | all |
