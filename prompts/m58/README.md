# harnessOS Milestone 58 — Prompt Chain (the schedule pause)

**pausing a schedule keeps its history and definition — due() skips paused schedules until resumed.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M58-0 | pause/resume | ScheduleRunner.pause/resume journal schedule.paused/resumed; due() and tick() skip paused. |
| M58-1 | tests and close-out | release **v2026.10.5.19** tagged. |
