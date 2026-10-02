# harnessOS Milestone 15 — Prompt Chain (the self-sustaining system)

Seven work orders (M15-0 … M15-6). Thesis: **the OS maintains itself —
auto-compacts journals before they grow too large, auto-backs up on a
schedule, auto-discovers and applies skills, auto-tunes budgets, and
auto-generates chaos scenarios. The operator only intervenes for approvals
and policy changes.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M15-0 | Auto-compaction (journals compact at a size threshold) | — |
| M15-1 | Auto-backup (periodic namespace backup) | — |
| M15-2 | Auto-skill distillation (the distiller runs after every N runs) | — |
| M15-3 | Auto-budget tuning (the profiler adjusts budgets from measured costs) | M15-2 |
| M15-4 | Auto-chaos (chaos scenarios generated from real journal patterns) | — |
| M15-5 | Integration: the fully autonomous system on camera | all |
| M15-6 | Close-out + v1.1.0 | all |
