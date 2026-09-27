# M8-2 — The chaos matrix

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m8/README.md`. Kill-and-resume was
proven at single points; this prompt makes the guarantee **systematic**: for
a canonical multi-effect run, inject a crash at EVERY seq position, resume,
and prove the final state is identical to the uninterrupted run.

## Scope
1. **`src/chaos.py`** — `chaos_matrix(run_spec_builder, runs_dir) -> report`:
   for each candidate cut position k (0..N of a reference run's journal):
   - execute the run in a subprocess (the train_worker pattern),
   - kill it as soon as its journal reaches k records (poll; timeout → skip
     with a note — some positions pass before a kill can land),
   - re-execute to completion,
   - compare the FINAL state to the uninterrupted reference: same
     `run.finished` answer, same set of effects (kind + key details), same
     final model/artifact ids where applicable.
   Returns a per-position report `{k: outcome}` with `identical | skipped |
   diverged`.
2. **Resume-equivalence definition** (documented in SPEC v8): two runs are
   equivalent when their finished answers match and their effect sequences
   match as multisets in order — journal *bytes* may differ (timestamps,
   resumed marks); *semantic state* must not.
3. At-least-once effects (re-executed dangling work) are permitted — the
   equivalence check compares effects as ORDERED SEQUENCES of (kind, key
   details), tolerant of duplicates only where the design allows them
   (re-executed dangling effects appear once per attempt; assert the final
   on-disk state, not the attempt count).

## Contract
The matrix is the proof: if any position diverges, the resume semantics are
broken — that is a kernel bug, not a test flake.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) the full matrix over a 4-effect canned run: every position
either identical or skipped-with-note, zero diverged; (2) the matrix over a
training run (train_worker pattern): every position produces the
byte-identical model artifact; (3) a deliberately broken resume (planted:
skip re-executing dangling effects) is DETECTED as diverged by the matrix
(the matrix must be able to fail).

## Guardrails
Skipped positions are honest — record why. No sleeps longer than necessary;
the matrix is parallelizable but serial is fine at this scale. Update
`PROGRESS.md`.
