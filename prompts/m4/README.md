# harnessOS Milestone 4 — Prompt Chain (experience and learning)

Seven work orders (M4-0 … M4-6). Thesis: **runs stop being isolated events —
the OS accumulates experience: memory that persists across runs, and traces
that compile into skills.** This is efficiency Stage 5 (the distiller: "interpret
once, cache the compiled skill") fused with Phase 3's memory design, built on
the journal-first foundation that makes both possible.

## Where this sits on the ladder

- **M0 (done)** — kernel protocol. **v0.2 (done)** — model seam, syscalls,
  handles. **M1 (done)** — many runs, bounded.
- **M2 (defined, pending)** — the believe pipe. **M3 (prompts ready)** — the
  model subsystem. **M4 does not depend on M2**, and depends on M3 only for
  the registry (skills are registry artifacts) — everything else stands alone.
- **M4 (this chain)** — experience and learning: episodic memory is the
  journal (already event-sourced), semantic memory is a derived index,
  procedural memory is distilled skills, and fork is time travel.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M4-0 | The memory index: semantic memory derived from journals | — |
| M4-1 | Recall as a syscall: the `[MEMORY]` context section | M4-0 |
| M4-2 | The distiller: trace mining → skill artifacts | M4-0 |
| M4-3 | Skill invocation: macros through the monitor, never around it | M4-2 |
| M4-4 | Fork and time travel: copy-on-write journals, what-if debugging | M4-0 |
| M4-5 | The learning curve: measured cost decay after distillation | M4-3 |
| M4-6 | Full demo + close-out (the exit criterion) | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v4**: skill/`run.forked` record types, new intents
  (`memory.recall`, `skill.run`, `run.fork`). Envelope stays v1.
- **Compatibility gates**: all four existing demos stay green through every
  prompt.
- **Determinism**: mining, scoring, and templating are pure and deterministic;
  the memory index is **derived state** — deleting it must rebuild identically
  from journals. Fork journals are new files (parent untouched), re-chained
  with renumbered records and an explicit `run.forked` lineage record.
- **Skills are macros, never a bypass**: every inner step goes through
  propose → decide → execute, and a skill's required capabilities must be a
  subset of the invoker's.
