# harnessOS Milestone 44 — Prompt Chain (the tour)

Five work orders (M44-0 … M44-4). Thesis: **the OS introduces itself —
`harness tour` walks a new operator through init, run, selfcheck, spend,
and the receipt in one sitting, in a sandbox that cleans up after
itself.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M44-0 | The tour command: guided stops, sandboxed, self-cleaning | — |
| M44-1 | Tour stops: init, run+story, selfcheck, spend | M44-0 |
| M44-2 | The tour demo | M44-1 |
| M44-3 | Close-out: docs, release v2026.10.5.5, all demos green | all |
