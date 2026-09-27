# M7-4 — Quotas and fairness

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m7/README.md`. Multi-tenancy without
quotas is a denial-of-service primitive. This prompt adds per-project token
quotas enforced at submission, and round-robin fairness across queued runs.

## Scope
1. **SPEC v7 addition** — new record type `quota.exceeded {run_id, project?,
   quota: {max_tokens}}` in the system journal; submission-time enforcement.
2. **RunManager quotas**: `RunManager(runs_dir, max_workers=1,
   project_quota_tokens=None)` — when a run's *project* (M6-5) has recorded
   cumulative token usage above the quota, `submit` journals
   `quota.exceeded` and refuses the run (`QuotaExceeded` raised to the
   caller). Usage accounting reuses the sched.completed totals.
3. **Fairness**: `run_all` executes queued runs in **round-robin by submit
   order per project** — no run starves behind a long-running peer in the
   same pool (with the thread pool, this means FIFO submit order per
   project; tests assert interleave order via a shared log).
4. CLI: `ps` gains a project column and a per-project token total.

## Contract
Quotas bound the future (submission), never rewrite the past (journals).
Fairness is ordering, not preemption — preemption remains future work.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a project over quota → `submit` raises `QuotaExceeded` and
journals `quota.exceeded`; (2) under quota → runs normally; (3) round-robin:
three runs with sleep-steps interleave (order-insensitive assertion on
start/finish overlap); (4) no quota configured → unchanged behavior.

## Guardrails
Quotas are accounting, not punishment — exceeding a quota is a journaled
event a human can act on. Update `PROGRESS.md`.
