# harnessOS Milestone 3 — Prompt Chain (the model subsystem)

Seven work orders (M3-0 … M3-6). Thesis: **agents can create, verify, and
compose models as governed artifacts** — the subsystem where the OS stops
managing agents' tools and starts managing their cognition.

## Where this sits on the ladder

- **M0 (done)** — the kernel protocol: ledger, monitor, capabilities.
- **v0.2 (done)** — real model seam, syscalls, pass-by-reference.
- **M1 (done)** — many runs, bounded: scheduler, fan-out, budgets, profiler.
- **M2 (defined, not built yet)** — the believe pipe: untrusted tool output is
  a *claim*; verification turns claims into *facts*; quarantine + approval
  queue. M3 does **not** depend on it: M3's gate uses registry status +
  capability injection, which M2 will later generalize to all claims.
- **M3 (this chain)** — the model subsystem.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M3-0 | Content-addressed artifacts, lineage, the registry ledger | — |
| M3-1 | ArchitectureSpec + the dry-run compiler (static checker) | M3-0 |
| M3-2 | TrainJob: journaled, checkpointed, **kill -9 resumable** training | M3-0, M3-1 |
| M3-3 | Eval suites, the gate, quarantine | M3-2 |
| M3-4 | Adapters: incremental training with regression gates | M3-2, M3-3 |
| M3-5 | Router: multi-base incorporation | M3-3 |
| M3-6 | Full-lifecycle demo + close-out (the exit criterion) | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v3**: artifact addressing, registry records, `train.*` record
  types, new intents. The journal envelope stays v1; M0/v0.2/M1 journals and
  demos stay green through every prompt (`demo/three_beats.py`,
  `demo/research_lite.py`, `demo/team_demo.py`).
- **Determinism**: training is seeded; per-run journals byte-replayable; a
  resumed training run must produce artifacts **byte-identical** to an
  uninterrupted one.
- **Honesty about scale**: the trainer backend is a `ToyTrainer` (pure-Python
  linear model, seeded GD). The protocol is the product — a real backend
  (PyTorch/MLX/remote GPU) slots behind the same Trainer interface with zero
  protocol changes. No new dependencies without a prompt.
