# M4-4 — Fork and time travel: copy-on-write journals

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m4/README.md`. Because every run is a
journal, **any moment of any run is a branch point**. This prompt adds fork:
derive a new run from a prefix of an old one — the what-if debugging primitive.

## Scope
1. **SPEC v4 addition**:
   - New record type: `run.forked {run_id, source_run_id, from_seq}` — the
     first record of a forked journal.
   - New intent: `run.fork {source_run_id, from_seq}` — admitted iff
     `allow_fork: true` and `from_seq` is within the source journal.
   - **Fork semantics (copy-on-write)**: the parent journal is never touched.
     The forked run's journal is a new file built as: `run.started` (new run
     id, narrowed capabilities, goal override optional) → `run.forked` → the
     source records `0..from_seq` **transformed**: payloads' `run_id` fields
     rewritten to the child id, `seq` renumbered after the two new records,
     `prev`/`hash` recomputed. The child then resumes through the normal
     replay path (dangling intents reprocessed, budget/turn state inherited
     from the prefix).
2. **`RunManager.fork(source_run_id, from_seq, capabilities=None, goal=None)
   -> child_run_id`** — builds the child journal, appends `sched.enqueued`
   (with parent reference), executes like any run. Effector `_fork` (attached
   run_manager, like spawn) returns `{kind: "fork", child_run_id}`.
3. Capabilities default to the source run's, narrowed by the forker's
   (`allow_spawn` stripped as always).

## Contract
The parent journal is byte-identical after a fork — always. The child journal
is self-consistent (chain verifies) and honestly labeled: `run.forked` names
the source and the branch point.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a run that ends `budget_exhausted` is forked before the
exhaustion point with a larger budget → the fork completes the task; the
parent's journal file is byte-identical before/after; (2) the child journal's
chain verifies and contains `run.forked` with the right `from_seq`; (3) forking
with `from_seq` beyond the source length → denied; (4) fork without
`allow_fork` → denied; (5) a forked run's `model.turn` usage accounting
includes the inherited prefix (no double-charging, no free rides).

## Guardrails
No time-travel for the parent — forks are new runs, new ids, new journals.
Update `PROGRESS.md`.
