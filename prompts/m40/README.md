# harnessOS Milestone 40 — Prompt Chain (the consolidation)

Five work orders (M40-0 … M40-4). Thesis: **the release line catches up
with the build — docs, changelog, and a single selfcheck command that
verifies the whole installed OS in one pass.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M40-0 | `harness selfcheck`: one command, whole-OS verification battery | — |
| M40-1 | The changelog and README catch up to v2026.10.5 | M40-0 |
| M40-2 | Deprecation discipline: the legacy entry point announces its successor | M40-0 |
| M40-3 | The consolidation demo: selfcheck green on the installed artifact | M40-2 |
| M40-4 | Close-out: release v2026.10.5.1, all demos green | all |
