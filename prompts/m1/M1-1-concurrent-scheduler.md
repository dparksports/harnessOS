# M1-1 — Concurrent execution

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m1/README.md`. `RunManager` executes
runs sequentially. This prompt makes it a scheduler: a worker pool with the
system journal recording which worker took what.

## Scope
1. **`RunManager.run_all(max_workers=4)`** — executes queued runs on a
   `concurrent.futures.ThreadPoolExecutor`; each run is one unit of work;
   worker identity is the thread name, recorded in `sched.dequeued`.
2. **Thread safety**: appends to the system journal are serialized by a lock
   *inside `RunManager`* (or a thin locked wrapper) — the `Ledger` class itself
   is not modified and each run's own journal is single-threaded by
   construction.
3. **Failure isolation**: a run that raises is recorded as
   `sched.completed outcome=failed` with the exception type in the payload;
   the pool continues; `run_all()` returns the outcome summary.

## Contract
Per-run journals remain single-writer and deterministic. The system journal's
ordering under concurrency is explicitly non-deterministic (README policy) —
tests must sort record views before asserting.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) four runs each sleeping ~0.5s in an effector command, executed
with `max_workers=2` — all finish and total wall-clock stays under 1.8s
(generous bound: serial would be ≥2.0s); (2) six runs with `max_workers=3` —
the set of `sched.dequeued` worker names contains at least two distinct
workers; (3) one run whose canned step raises → its outcome is `failed`, the
other runs still complete, system chain verifies.

## Guardrails
No shared mutable state between runs beyond the locked system journal.
No retries, no preemption — those are later milestones. Update `PROGRESS.md`.
