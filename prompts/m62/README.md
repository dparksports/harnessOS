# harnessOS Milestone 62 — Prompt Chain (the run listing)

**`harness runs` — list runs filtered by outcome and owner.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M62-0 | filters | harness runs [--status s] [--owner o] [--last N] over sched.completed. |
| M62-1 | tests and close-out | release **v2026.10.5.23** tagged. |
