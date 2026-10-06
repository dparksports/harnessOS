# harnessOS Milestone 48 — Prompt Chain (the dry run)

**ask what a run WOULD do before it does it — a dry-run pass decides every step against the monitor and estimates cost, executing nothing.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M48-0 | dry_run_report | `scheduler.dry_run_report(spec)` — every intent decided against the declared capabilities, estimates only, nothing executed, nothing journaled. |
| M48-1 | the CLI knob | `harness run submit --dry-run` returns the report instead of executing. |
| M48-2 | tests and close-out | a run with a denial shows it in the report with no files created; release **v2026.10.5.9** tagged. |
