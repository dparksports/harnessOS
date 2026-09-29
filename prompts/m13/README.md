# harnessOS Milestone 13 — Prompt Chain (scale and federation)

Seven work orders (M13-0 … M13-6). Thesis: **the system leaves the single
machine — distributed registries, remote compute dispatch, cross-project
workflow composition, and a federation protocol that lets independent
harnessOS instances share verified facts and packaged skills.**

## Ladder position

- **M0 → M12** — protocol, I/O, concurrency, models, memory, trust,
  platform, speed, operations, convergence, production readiness.
- **M13 (this chain)** — scale and federation: the last single-machine
  assumption is removed.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M13-0 | Distributed registry protocol (gossip-based replication) | — |
| M13-1 | Remote compute dispatch (GPU worker protocol) | M13-0 |
| M13-2 | Cross-project workflow composition | M13-0 |
| M13-3 | Federation: verified fact exchange between instances | M13-0, M13-1 |
| M13-4 | Self-improving loop: distiller → skills → workflows | M4, M6 |
| M13-5 | Integration: the full distributed system under stress | all |
| M13-6 | Scale demo + the definitive release | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance =
  commands exit 0.
- **Additive SPEC v13**; envelope stays v1; all demos stay green.
- **Network features use localhost fixtures in tests** — no live network.
- **Consensus is gossip-based** (eventual consistency, no coordinator).
