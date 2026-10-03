# harnessOS Milestone 24 — Prompt Chain (the operator console)

Seven work orders (M24-0 … M24-6). Thesis: **one command surface for the
whole OS — everything an operator does, from day-one onboarding to
day-one-hundred operations, through a single `harness` CLI that reads and
writes the same ledger.**

M23 made the OS always-on. M24 makes it operable: scaffold a project,
drive runs, answer approvals, read the journal, serve workflows, manage
schedules, and watch the loop — without writing Python.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M24-0 | The `harness` entrypoint: one CLI, subcommands, `--json` mode | — |
| M24-1 | `harness init`: project scaffolding (runs dir, config, sample workflow) | M24-0 |
| M24-2 | Run operations: submit/status/wait + the approval queue commands | M24-1 |
| M24-3 | Observability: journal verify/tail, doctor, metrics, dashboard | M24-1 |
| M24-4 | Operations: serve, schedule add/ls/rm, watch, backup/restore | M24-1 |
| M24-5 | The operator demo: a full day-1 workflow driven entirely through the CLI | M24-2–4 |
| M24-6 | Close-out: docs, release v2.4.0, all demos green | all |
