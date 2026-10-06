# harnessOS Milestone 46 — Prompt Chain (the retention policy)

**the OS forgets on purpose — trash ages out, journals compact on policy, and the watch loop applies both every maintenance pass.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M46-0 | retention artifacts | a `retention` registry artifact (trash_age_s, compact_threshold) read by the maintenance pass. |
| M46-1 | apply_retention | `retention.apply_retention(runs_dir, registry)` — deletes trash entries older than the window (permanent, journaled) and compacts oversized journals. |
| M46-2 | watch integration | the WatchLoop maintenance phase applies retention before gossip. |
| M46-3 | tests and close-out | tests with aged fixtures; release **v2026.10.5.7** tagged, all demos green. |
