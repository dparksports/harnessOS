# M10-2 — Preemption and priorities

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m10/README.md`. M1-1 deferred
preemption. Now: runs can yield at turn boundaries, and the scheduler can
reclaim the pool for higher-priority work.

## Scope
1. **SPEC v10 addition** — `RunSpec` gains `priority: int` (default 5,
   lower runs first) and runs become **preemptible at turn boundaries**:
   when a higher-priority run is queued and the pool is saturated, a running
   low-priority run finishes its current turn/intent and yields (its journal
   already IS the checkpoint — suspension is the M0 resume path).
2. **Scheduler**: `run_all` drains in priority-band order (band 0 = highest);
   within a band, FIFO. A yielded run re-queues with its remaining state.
   `sched.preempted {run_id, by_run_id?}` journaled.
3. **Fairness invariant**: a preemption NEVER loses work — yield is
   cooperative at turn boundaries only; at-least-once effects still hold.
4. **CLI**: `ps` gains a priority column.

## Contract
Preemption is cooperative (turn boundaries), journaled, and never loses
journal state. The monitor and ledger are untouched.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a saturated pool with a priority-0 run queued behind
priority-9 runs → the priority-0 run starts first; (2) a preempted run
resumes and completes identically to an uninterrupted one (effects match);
(3) `sched.preempted` records exist; (4) chaos-matrix spot check still zero
diverged.

## Guardrails
Cooperative only — no SIGSTOP, no thread interruption. Update `PROGRESS.md`.
