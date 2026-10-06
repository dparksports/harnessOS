# harnessOS Milestone 59 — Prompt Chain (the run timeout)

**a wall-clock ceiling per run — between turns the agent checks elapsed time and finishes with a timeout verdict.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M59-0 | wall clock | RunSpec.wall_clock_s; the agent loop checks before each turn and finishes with 'wall clock timeout'. |
| M59-1 | tests and close-out | a slow model hits the ceiling; release **v2026.10.5.20** tagged. |
