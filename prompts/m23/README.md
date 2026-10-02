# harnessOS Milestone 23 — Prompt Chain (the always-on OS)

Seven work orders (M23-0 … M23-6). Thesis: **the OS runs when nobody is
watching — durable schedules, event triggers, and waiting that survives
restarts, all journaled like everything else.**

M22 put real models behind the kernel. M23 gives the OS a sense of time:
cron-style schedules, triggers that wake runs on events, and durable
waiting — plus the guards that make unattended operation safe (budget
ceilings, quiet hours, escalation to the approval queue).

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M23-0 | The scheduler clock: journaled cron-style schedules | — |
| M23-1 | Event triggers: journal/file/webhook events wake runs | M23-0 |
| M23-2 | Durable waiting: a run parked on an external event resumes across restarts | M23-0 |
| M23-3 | Unattended guards: budget ceilings, quiet hours, unattended escalation | M23-0 |
| M23-4 | The watch loop: one long-running process orchestrating schedules + triggers + maintenance | M23-1–3 |
| M23-5 | The overnight demo: scheduled + triggered runs surviving a restart | M23-4 |
| M23-6 | Close-out: release v2.3.0, all demos green | all |
