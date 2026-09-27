# M6-4 — The operator console

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m6/README.md`. Operators currently
reassemble state from grep and replay. This prompt consolidates the console:
**ps, logs, cat, grant, revoke** — and makes capability grants *journaled
events* instead of file edits.

## Scope
1. **`cli.py ps [runs_dir]`** — one line per run from the system journal:
   run id, outcome, tokens, worker (latest sched records win).
2. **`cli.py logs <run_id> [runs_dir]`** — the run's journal via the existing
   `replay` rendering.
3. **`cli.py cat <run_id> <artifact_path> [runs_dir]`** — prints a stored
   artifact (refusing `..`/absolute escapes — same path discipline as the
   effector).
4. **Grants become events**: `cli.py grant <run_id> <capability-json>
   [runs_dir]` and `revoke <run_id> <capability-key> [runs_dir]` append
   `grant.granted {run_id, capabilities, by: operator}` /
   `grant.revoked {run_id, capability_key}` records to the system journal.
   `RunManager` applies the journaled grant history when constructing a run's
   capabilities (replay-safe: the journal is the authority, as everywhere).
5. `ps`/`logs`/`cat` are read-only; `grant`/`revoke` are the only console
   writes and they are audited like everything else.

## Contract
The console reveals; it does not decide. Grants change future capability
*views* only — a journal records what was, and revocation cannot rewrite it.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) `ps` lists a known run with its outcome; (2) `logs` exits 0
and includes the run's goal; (3) `cat` prints an artifact's content and
refuses `..` escapes; (4) `grant` + a subsequent run in the same process
shows the granted capability in `run.started`; (5) `revoke` removes it from
the *next* run's view (prior runs unaffected — the journal is append-only).

## Guardrails
Console commands are thin over existing primitives — no new storage, no new
authority. Update `PROGRESS.md`.
