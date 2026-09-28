# harnessOS Milestone 10 — Prompt Chain (1.0: from POC to product)

Seven work orders (M10-0 … M10-6). Thesis: **the POC becomes a product** —
installable, preemptive, backed by real compute, with composed models,
LLM-assisted verification (behind gates), and the documentation that makes
it transferable. This milestone opens the deliberately-deferred frontier:
every item here was explicitly postponed by an earlier milestone with a
rationale, and each now has a test-first path.

## Ladder position

- **M0 → M8 (done)** — protocol through operations.
- **M9 (done)** — convergence: the audit closed with regression tests.
- **M10 (this chain)** — 1.0: packaging, preemption, real backends,
  composition, LLM verifiers, and the documented release.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M10-0 | Packaging: pyproject, entry points, single-source version | — |
| M10-1 | LLM-assisted verifiers (env-gated, never in the test suite) | M10-0 |
| M10-2 | Preemption + priorities in the scheduler | M10-0 |
| M10-3 | A real Trainer backend (NumPyReferenceTrainer) + backend contract | M10-0 |
| M10-4 | Model composition: adapter merging behind the eval gate | M10-3 |
| M10-5 | Documentation: ADRs for every milestone decision + tutorials | — |
| M10-6 | Release demo + v1.0.0 close-out | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v10**; envelope stays v1; all nine demos stay green.
- **Deferred-frontier discipline**: each feature names the milestone that
  deferred it and the rationale that justified opening it now.
- **LLM verifiers are opt-in**: disabled unless `HARNESSOS_LLM_VERIFIER` is
  configured; the test suite never calls them; deterministic verifiers
  remain the default chain.
- **New dependencies allowed now**: `numpy` (M10-3) — the first since
  `requests`, with the same pinned-requirements discipline.
