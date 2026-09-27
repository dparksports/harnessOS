# M1-2 — `spawn_run` and capability narrowing

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m1/README.md`. Runs exist and execute
concurrently; nothing lets a run *create* another run. This prompt adds
programmatic fan-out with the security rule that makes it safe: **a child's
capabilities must be an explicit subset of its parent's.**

## Scope
1. **SPEC.md v2 addition**:
   - New intent: `spawn_run {child_goal, child_steps?, child_capabilities}`.
   - New record type: `run.spawned {run_id, child_run_id, child_goal}` in the
     parent's journal; child `run.started` gains additive field
     `parent_run_id`.
   - Capabilities gain `allow_spawn` (boolean). Children never inherit it —
     `allow_spawn` is stripped from child capabilities (one depth level in M1).
2. **Monitor** (still pure): `spawn_run` is admitted iff `allow_spawn` is true
   **and** `child_capabilities` is a subset of the parent's (per-list subset on
   `allow_commands` / `allow_read_paths` / `allow_domains`; child boolean flags
   must be false or absent). Deny reasons: `spawn not granted` /
   `capability escalation denied`.
3. **Effector**: gains an optional injected `run_manager`; an admitted
   `spawn_run` builds a child `RunSpec` (goal, steps, narrowed capabilities,
   workspace subdirectory of the parent's) and `submit()`s it — the child runs
   on the pool, asynchronously. Without a `run_manager`, the effect returns an
   error receipt. Parent journals `run.spawned` after admission.
4. `RunManager.drain()` — block until all submitted work completes (used by
   tests and demos).

## Contract
Admission precedes child creation, as with every effect. The subset check is
pure. Envelope unchanged — additive record types and fields only.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a parent with `allow_spawn: true` spawns two children (each
writes a different file) — both child journals reach `run.finished`,
`parent_run_id` set, `drain()` returns; (2) a spawn whose child capabilities
include a command the parent lacks → `intent.denied` with
`capability escalation denied`, no child created, no child journal;
(3) a child spec containing `allow_spawn: true` → admitted only after the
monitor confirms the flag was stripped (assert child caps).

## Guardrails
Children never inherit capabilities implicitly — explicit grants only,
validated as a subset. One depth level; grandchildren are M2 material.
Update `PROGRESS.md`.
