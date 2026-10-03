# harnessOS Milestone 28 — Prompt Chain (the fleet OS)

Six work orders (M28-0 … M28-5). Thesis: **one machine keeps books; a
fleet keeps the same books everywhere — node identity, mergeable
journals, and cross-node work, all still ledger-first.**

M27 gave the OS a human voice. M28 gives it a body of many machines:
nodes announce themselves, their journals merge into one auditable
timeline, work dispatches across nodes, and the whole fleet reports its
health from one command.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M28-0 | Node identity: every project names itself; peers are known | — |
| M28-1 | The fleet timeline: per-node journals merge into one auditable view | M28-0 |
| M28-2 | Cross-node dispatch: a governed run lands on another node and its receipt comes home | M28-1 |
| M28-3 | Fleet health: one command reads every node's doctor, metrics, and head | M28-1 |
| M28-4 | The fleet demo: two nodes, gossip, a dispatched run, one merged audit | M28-2–3 |
| M28-5 | Close-out: docs, release v2.8.0, all demos green | all |
