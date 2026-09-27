# M3-0 — Content-addressed artifacts, lineage, and the registry ledger

## Context
Read `PROGRESS.md`, `SPEC.md` (v2), `prompts/m3/README.md`. M1 is complete:
scheduler, fan-out, budgets, profiler. This prompt adds the artifact model:
**immutable, content-addressed, lineage-linked** — the git-like substrate the
whole model subsystem stands on.

## Scope
1. **SPEC v3 (additive)**:
   - Artifact id: `sha256:<64 hex>` of `canonicalize({kind, content})`.
   - Kinds: `dataset`, `arch_spec`, `model`, `adapter`, `eval_suite`,
     `eval_report`, `router`.
   - Lineage: `{parents: [artifact_ids], created_by: <run_id>}`.
   - New registry ledger `runs/registry.journal.jsonl` (same `Ledger` class)
     with record type `registry.published {artifact_id, kind, name, lineage,
     gate}` where `gate = {suite_name: str} | null`.
   - Publishing is append-only and **deduplicated**: republishing identical
     content under the same name appends nothing.
2. **`src/registry.py`** — `Registry(runs_dir)`:
   - `register(kind, name, content, created_by, parents=None, gate=None) ->
     {artifact_id, deduped}` — dedup checks the registry journal, not the
     store.
   - `by_id(id)`, `by_name(name)` (latest wins), `all(kind)`; content of a
     published artifact is byte-identical on every lookup (immutability).
   - Appends protected the same way as the system journal (lock is per-process
     here; the registry is not yet shared across threads).
3. Content lives in the artifact store (`<workspace or runs>/artifacts/` by
   artifact id), the registry journal holds ids + lineage — never bodies.

## Contract
Same `Ledger` class, same envelope. The registry never mutates published
content — immutability is what makes copy-on-write lineage free.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: registering the same dataset twice returns the same `artifact_id`
with `deduped: True` and exactly one `registry.published` record; ids differ
when content differs by one byte; `by_name` returns the latest; lineage and
`created_by` round-trip; registry chain verifies; existing M1 suite untouched.

## Guardrails
No intents yet — the registry is a library this milestone's later prompts wire
into the monitor and effector. Update `PROGRESS.md`.
