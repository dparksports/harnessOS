# harnessOS Milestone 45 — Prompt Chain (the fair share)

**one owner's bulk never starves another owner's single run — the drain interleaves owners round-robin, then priority, then FIFO.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M45-0 | owner fairness | drain order interleaves distinct owners round-robin before priority and FIFO, via a pure `drain_order(pending)` combinator in the scheduler. |
| M45-1 | the lane knob | RunSpec gains `owner`; unset owners drain as one anonymous lane. |
| M45-2 | tests and demo | a test proving one 10-run owner cannot starve a 1-run owner, and a compact demo. |
| M45-3 | close-out | docs, PROGRESS.md record, release **v2026.10.5.6** tagged, all demos green. |
