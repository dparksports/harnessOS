# M8-3 — The migration harness

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m8/README.md`. The SPEC evolved v1→v7
additively, so old journals replay unchanged — but someday a migration will
be unavoidable. This prompt builds the harness **before** it is needed, with
a real sample migration to prove it.

## Scope
1. **SPEC v8 addition** — migrations are ordered, named, idempotent
   transforms over journals: each declares `{"name": str, "applies_to":
   {"max_record_version": 1}, "transform": <pure function>}`. A migration
   may only ADD fields (never drop or rewrite semantics) and must be
   idempotent (running twice = running once).
2. **`src/migrations.py`** — the registry of migrations + `migrate(journal_
   path, dry_run=False) -> report`:
   - loads the journal, verifies the chain,
   - applies each applicable migration in order (transform per record),
   - re-chains (seq/prev/hash recomputed — the file is rewritten atomically
     via the `.new` + rename pattern),
   - records the applied migration names in a `journal.migrated` record
     (new type),
   - dry_run reports what would change without writing.
3. **The sample migration**: `backfill-usage` — for `model.turn` records
   predating usage metering that carry a context, add estimated `usage`
   (chars/4 rule) and mark `"usage_estimated": true` in the payload
   (additive field).
4. **Verification**: after migration, the chain verifies AND the journal is
   semantically equivalent (the migration report lists per-record changes;
   a second migrate is a no-op).

## Contract
Migrations are additive and idempotent, verified before and after. The
pre-migration journal is archived (M8-0's mechanism) before the rewrite.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a pre-usage M0 journal migrates: model.turns gain estimated
usage, chain verifies, idempotent (second migrate = zero changes); (2) the
archive contains the pre-migration bytes; (3) a migration that DROPS a field
is rejected by the harness (transform output missing a key the input had →
abort); (4) the full suite still passes on migrated journals.

## Guardrails
The harness archiving before rewriting is mandatory. Update `PROGRESS.md`.
