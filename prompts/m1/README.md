# harnessOS Milestone 1 — Prompt Chain (many runs, bounded)

Six work orders (M1-0 … M1-5). Thesis: **the OS stops being a single agent and
becomes a governed multi-run system** — a scheduler with its own journal,
programmatic fan-out with capability narrowing, budgets enforced as a kernel
resource, and a profiler so the next optimization is measured, not guessed.

## Prerequisites

The **v0.2 chain (`prompts/v0.2/` V0–V4) must be executed first** — M1 builds on
the venv, the new syscalls, pass-by-reference handles, the context builder, and
the real-model seam.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M1-0 | The system ledger + RunManager (the OS itself is journaled) | — |
| M1-1 | Concurrent execution (worker pool) | M1-0 |
| M1-2 | `spawn_run` intent + capability narrowing (child ⊆ parent) | M1-0, M1-1 |
| M1-3 | Budgets: token metering + enforcement | M1-1 |
| M1-4 | The profiler: attribution before optimization | M1-3 |
| M1-5 | Team demo + close-out (the exit criterion) | all |

## Standing rules

- One prompt per session, in order; repo carries state (`SPEC.md` v2 additive
  bumps, `PROGRESS.md` journal); acceptance = commands exit 0; everything runs
  through `bash scripts/test.sh` (venv).
- **Compatibility gates:** `demo/three_beats.py` and the full M0/v0.2 suite stay
  green through every prompt. Journal envelope stays v1; all changes additive.
- **Determinism policy:** per-run journals remain deterministic; the *system*
  journal's ordering under concurrent execution is not — assertions must be
  order-insensitive (sort before comparing), and timing assertions get generous
  bounds. Flaky tests are a bug in the test, not in the scheduler.
