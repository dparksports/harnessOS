# M1-0 — The system ledger and the RunManager

## Context
Read `PROGRESS.md`, `SPEC.md` (v2), `prompts/m1/README.md`. v0.2 is complete:
venv, new syscalls, artifact handles, context builder, model seam. Every run
already journals itself; **the OS does not journal itself yet**. This prompt
gives the scheduler its own ledger, reusing the same Ledger class.

## Scope
1. **SPEC.md v2 addition (additive)** — the system journal
   `runs/system.journal.jsonl`: same envelope, same hash rules, new record
   types: `sched.enqueued {run_id, goal, parent_run_id?}`,
   `sched.dequeued {run_id, worker}`, `sched.completed {run_id, outcome,
   tokens_in?, tokens_out?}` (`outcome`: `finished | failed |
   budget_exhausted`).
2. **`src/scheduler.py`**:
   - `RunSpec` — run_id (auto-generated `run-<n>`), goal, capabilities,
     model, steps (canned) or model config, workspace path.
   - `RunManager` — `submit(spec) -> run_id` (appends `sched.enqueued`),
     `run_all()` executes queued runs **sequentially in this prompt**,
     appending `sched.dequeued` / `sched.completed` around each.
   - The system journal wraps the existing `Ledger` — no second journal
     implementation.
3. Agent runs keep writing their own per-run journals, unchanged.

## Contract
A single run's behavior is bit-for-bit unchanged. The system journal is a new
layer *above* runs, never inside them.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: submit 3 canned runs via `RunManager.run_all()` → each run journal
ends in `run.finished`; the system journal contains exactly one
enqueued/dequeued/completed triple per run, chain verifies; `sched.completed`
outcomes all `finished`; M0 three-beats still green.

## Guardrails
Same Ledger class, same envelope — the system journal is not a new format.
No concurrency yet (M1-1). Update `PROGRESS.md`.
