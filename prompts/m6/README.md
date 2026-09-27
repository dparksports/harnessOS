# harnessOS Milestone 6 — Prompt Chain (the platform)

Seven work orders (M6-0 … M6-6). Thesis: **the OS becomes a platform others
can build on** — declarative workflows replace hand-run scripts, skills ship
as versioned packages, agents are served as endpoints, operators get a
console, and projects isolate tenants. This is Phase 6 (userland and
ecosystem) of the original design.

## Ladder position

- **M0 / v0.2 / M1 / M3 / M4 (done)** — protocol, I/O, concurrency, models,
  experience. **M5 (done)** — the believe pipe.
- **M6 (this chain)** — userland and ecosystem: everything before this made
  the OS *correct*; M6 makes it *usable* and *distributable* without touching
  kernel semantics.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M6-0 | Workflow manifests: declarative, validated plans | — |
| M6-1 | The workflow engine: manifests as governed multi-run plans | M6-0 |
| M6-2 | Skill packages: versioned, checksummed, installable | M6-0 |
| M6-3 | Serving endpoints: workflows over HTTP, per-request grants | M6-1 |
| M6-4 | The operator console: ps / logs / cat / grant / revoke | M6-1 |
| M6-5 | Projects: namespaces, per-project registries and approvals | M6-2 |
| M6-6 | Platform demo + close-out (the exit criterion) | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v6**: manifests, packages, endpoints, projects. Envelope
  stays v1. Nothing here changes monitor/ledger semantics — userland compiles
  DOWN to the same intents, capabilities, and journal records.
- **Compatibility gates**: all six prior demos stay green through every
  prompt.
- **Determinism**: manifests and packages are content-addressed like every
  artifact; endpoints bind fixed ports in tests; concurrency assertions stay
  order-insensitive.
