# harnessOS Milestone 7 — Prompt Chain (the fast path)

Seven work orders (M7-0 … M7-6). Thesis: **the OS gets fast — the remaining
efficiency stages (3 and 4) land with measured results**: prefix discipline
for provider cache hits, semantic memoization of model turns, model tiering
(big.LITTLE for agents), idempotent read-only workflows, and quotas. Every
claim is a number from the profiler, not prose.

## Ladder position

- **M0 / v0.2 / M1 / M3 / M4 / M5 / M6** — protocol, I/O, concurrency,
  models, experience, trust, platform. All done.
- **M7 (this chain)** — closes the efficiency plan: Stage 3 (cache-aware
  kernel) and Stage 4 (heterogeneous compute). After M7, every optimization
  from the original performance design is either implemented or explicitly
  deferred with a measurement proving the gap is elsewhere.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M7-0 | Prefix discipline + the `prefix_share` metric | — |
| M7-1 | Turn memoization: identical context → identical response, free | M7-0 |
| M7-2 | Model tiering: big.LITTLE for agent steps | M7-1 |
| M7-3 | Idempotent read-only workflows | M6-1 |
| M7-4 | Quotas and fairness | M1-1 |
| M7-5 | The benchmark harness + regression gate | M7-0..M7-3 |
| M7-6 | The speed demo + close-out (the exit criterion) | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v7**: cache records, tiering policy, quotas. Envelope stays
  v1; all seven prior demos stay green through every prompt.
- **Numbers, not vibes**: every optimization ships with a profiler-based test
  asserting the win (cache hit rates, prefix share, token decay). An
  optimization without a measurement is reverted.
- **Determinism preserved**: memoization is keyed by content hashes;
  tiering policies are deterministic; byte-identical canned runs remain
  byte-identical.
