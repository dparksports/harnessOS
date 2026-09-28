# harnessOS Milestone 9 — Prompt Chain (convergence)

Seven work orders (M9-0 … M9-6). Thesis: **the code matches its
documentation** — every finding in `docs/AUDIT.md` closes with a regression
test, and the docs are updated to match whatever remains.

## Ladder position

- **M0 → M8 (done)** — protocol, I/O, concurrency, models, experience, trust,
  platform, speed, operations.
- **M9 (this chain)** — convergence: the audit-driven closure of known bugs
  (P1), incomplete promises (P2), and the cheap latent risks (P3), plus the
  deferred frontier items that are now cheap (package signing, real-model
  tiering).

## Feature list → dependency order

| Prompt | Feature | Closes AUDIT |
|---|---|---|
| M9-0 | Believe-pipe completeness: ask-branch waiting propagation, `run.spawned` on approved asks, claims for `run_command` stdout | #1, #2, #8 |
| M9-1 | Memory index full coverage: all M3–M6 record types | #9 |
| M9-2 | Verifier unification: `gate_status` routed through facts | #6 |
| M9-3 | Real-model tiering (`model_for` on `OpenAICompatModel`), caller-grant merge, file-external freshness | #7, #5, #10 |
| M9-4 | Registry concurrency + scale: read/write lock, per-instance disk-truth cache | #12, #13 |
| M9-5 | Package signing (HMAC) + manifest skill-coverage static check + endpoint grants wiring | #3, #11 |
| M9-6 | Convergence demo + AUDIT closure + docs sweep + close-out | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Every fix ships with a regression test that fails without it.**
- **Additive SPEC v9** (claim scope for stdout, signing fields, grants
  wiring). Envelope stays v1; all eight demos stay green through every
  prompt.
- **Docs are code**: where the implementation is narrower than the doc and
  the narrow behavior is correct, the DOC is updated in the same prompt —
  no doc/code drift survives M9.
