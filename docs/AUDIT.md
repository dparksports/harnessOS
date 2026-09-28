# harnessOS — Known-Issues Register (Audit, 2026-09-27)

Source: full code audit after Milestone 7. Status: **all items open** at the
time of writing; each is scheduled for closure in the M9 chain
(`prompts/m9/`), with a regression test required per fix. Update the Status
column as items close.

Severity legend: **P1** real bug — fix before release; **P2** incomplete
promise — behavior is narrower than the docs; **P3** latent scale/complete
later.

## P1 — real bugs

### #1 Waiting marker swallowed in the ask-approved branch
`src/agent.py` (ask-approved branch of `_process_intent`, ~line 216): the
`_maybe_claim(...)` return is not checked. A human-approved intent whose
fetch produces a claim needing separate approval (`ask_on.claims`) continues
instead of parking. The normal admit branch (~line 240) handles this
correctly.
**Fix:** propagate the marker like the normal branch. **Test:** ask-approved
fetch under `ask_on.claims` parks, then finishes after the claim approval.

### #2 `run.spawned` missing on human-approved spawns
Same branch: the effect executes but `run.spawned` is never journaled —
approved spawns lose their lineage record.
**Fix:** mirror the normal path's spawn handling. **Test:** ask-approved
spawn → child + lineage record present.

### #3 `server.py` accepts `grants` and ignores it
`src/server.py::serve(grants=...)` stores the dict (line ~73) and the
request handler never reads it. The M6-3 milestone text promised
operator-configured per-endpoint grants.
**Fix:** apply grants to served runs' capabilities + `GET /health` exposes
them. **Test:** a served run's capabilities include the endpoint grants.

### #4 Concurrent identical workflow submissions collide
`RunManager.run_workflow` derives the run id from parent + name + params
hash — two simultaneous identical submissions share one journal; the
interleave is undefined. Latent: unexercised by tests (the demos serialize).
**Fix:** serialize per-key at submit, or suffix on journal-exists.
**Test:** two threads submitting identical params → two finished runs,
chains verify.

## P2 — incomplete promises

### #5 `run_workflow` ignores caller grants
M6-1 promised supervisor capabilities = manifest declaration merged with the
caller's grants. Implementation uses only the manifest declaration (safe
direction — no elevation — but the merge is absent).
**Fix:** `run_workflow(..., caller_capabilities=None)` intersecting grants.
**Test:** caller-limited manifest step denied.

### #6 Gate unification never landed
M5-5 said `Registry.gate_status` would be re-expressed through the fact
ledger (eval reports as verified claims about models). Implementation: facts
are published, but `gate_status` still runs its own eval-report scan.
**Fix:** route `gate_status` through fact lookups with identical semantics
(M3 gate tests must pass unchanged).

### #7 Model tiering is canned-only
`model_for` exists on `TieredCannedModel`; `OpenAICompatModel` lacks it, so
the agent's `hasattr` guard silently disables tiering for real providers.
**Fix:** two-endpoint support on `OpenAICompatModel` + fixture tests.

### #8 Believe-pipe scope: `run_command` stdout unclaimed
Claims cover `fetch_url` and external `read_file`; process stdout is also
external-world output. Either route it through the claim pipeline
(`process` source kind) or document the exclusion in SPEC v9 with rationale.

### #9 Memory index coverage stops at M2-era records
`src/memory.py::_record_doc` indexes goals, effects, denials, finished
answers — not claims, verdicts, facts, spawned runs, train records, workflow
completions, or grants. Recall cannot surface M3–M6 events.
**Fix:** extend `_record_doc`; rebuild-guarantee tests for each type.

### #10 Readonly replay freshness covers web only
`RunManager._replayable_run` re-observes fetch URLs; `file-external` reads
(absolute paths under `allow_read_paths`) have no freshness check — a
changed local file does not invalidate a readonly replay.
**Fix:** hash external reads at claim time and re-observe at replay
validation.

## P3 — latent / scale

### #11 Static skill-coverage check missing
`validate_manifest` doesn't resolve `skill` steps against the registry;
undeclared skill capabilities are only caught at runtime by the monitor
(safe, but contradicts the static-analysis promise for skill-based
workflows).

### #12 Registry read/write race
`Registry._all_records` reads the journal without a lock while `register`
may append concurrently (different threads). Single small writes under
`O_APPEND` make this unlikely but not impossible; unexercised by tests.

### #13 Registry read complexity
`_all_records` re-reads the whole file per call; `gate_status`/`by_name`
rescan per lookup — O(n²)-ish patterns that are fine at POC scale.

### #14 M8 unbuilt
Compaction, backup/restore, the chaos matrix, migrations, doctor/stats are
designed (`prompts/m8/`) but not implemented. The chaos matrix is the
systematic proof the current single-point resume tests approximate.

## Known and documented (not bugs)

- **At-least-once effects on resume** — SPEC-documented; dangling admitted
  effects re-execute.
- **Claim content is data, never instructions** — SPEC v5 first law.
- **Turn-cache loss costs money only** — the cache is disposable.
- **Demo namespaces are wiped at start** — state never leaks between
  executions (fixed after the M5 close-out caught the poison demo).
- **Registry reads re-read from disk** — the file is the truth; instances
  are views (fixed in M3 after the stale-read bug).
- **`O_APPEND` + `reload()`** — multi-instance append safety (fixed in M3
  after the M6-3-era corruption was found and the M1 tests caught the
  reload race).

## Closure plan

| Batch | Items | Vehicle |
|---|---|---|
| 1 | #1, #2, #3 | M9-0 / M9-5 regression tests |
| 2 | #8, #9, #6, #7, #5, #10 | M9-0…M9-3 |
| 3 | #11, #12, #13 | M9-4 / M9-5 |
| 4 | #14 (M8 chain) | `prompts/m8/` execution |

Each closure requires a regression test that fails without the fix, and an
update to this file's Status.
