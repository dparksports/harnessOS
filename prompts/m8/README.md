# harnessOS Milestone 8 — Prompt Chain (resilience and operations)

Six work orders (M8-0 … M8-5). Thesis: **the OS is boring to operate — it
survives crashes, upgrades, and time.** The journal made everything
replayable; this milestone makes that guarantee systematic (the chaos
matrix), manages journal growth (snapshot + compaction), survives hardware
(backup/restore), and formalizes change (the migration harness). This is the
release milestone: after M8, the system is hardened and versioned.

## Ladder position

- **M0 → M7 (done)** — protocol, I/O, concurrency, models, experience, trust,
  platform, speed.
- **M8 (this chain)** — operations. Nothing here adds authority or features;
  everything here extends the life of what exists.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M8-0 | Snapshot & compaction: journals manage their own growth | — |
| M8-1 | Backup & restore: a project survives the machine | M8-0 |
| M8-2 | The chaos matrix: kill at every seq, resume, prove equivalence | M8-0 |
| M8-3 | The migration harness: versioned, verified change | M8-0 |
| M8-4 | Doctor & stats: the operator's complete view | M8-0 |
| M8-5 | The resilience demo + release close-out | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v8**: snapshot/compaction semantics, backup format,
  migration rules. Envelope stays v1.
- **Compatibility gates**: all seven prior demos stay green through every
  prompt. Compaction and migration must never lose a record that any demo or
  test still needs — archives are verified, never discarded silently.
- **Determinism**: chaos-matrix outcomes must be identical across positions;
  backups restore to byte-identical journals.
