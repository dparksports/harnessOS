# harnessOS Milestone 25 — Prompt Chain (the governance pack)

Seven work orders (M25-0 … M25-6). Thesis: **governance is code —
versioned, self-tested, explainable policy packs that ship with the OS
and travel across projects like any other artifact.**

Today the rules live implicitly in capability dicts and monitor code.
M25 makes them explicit artifacts: declarative rules that the monitor
consults, test vectors that prove the pack does what it claims, a diff
and lifecycle like any artifact, and an `explain` that answers *why*
from the journal.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M25-0 | Policy packs: declarative rules as registry artifacts | — |
| M25-1 | Policy evaluation wired into the monitor | M25-0 |
| M25-2 | Policy self-tests: test vectors gate pack verification | M25-1 |
| M25-3 | Policy explain: journal-driven "why was this denied" | M25-1 |
| M25-4 | Policy lifecycle: version, diff, signed export/install | M25-2 |
| M25-5 | The governance demo: two packs, a vector catch, a cross-project install, an explain | M25-4 |
| M25-6 | Close-out: docs, release v2.5.0, all demos green | all |
