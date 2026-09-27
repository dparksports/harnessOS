# M8-1 — Backup and restore

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m8/README.md`. Journals are files;
this prompt makes surviving the machine explicit: **backup a namespace,
restore it, prove it byte-for-byte.**

## Scope
1. **SPEC v8 addition** — a backup is a directory
   `<dest>/harnessos-backup-<ts>/` containing the copied namespace tree
   (journals, registries, workspaces, approvals) plus a `MANIFEST.json`
   listing every file with its sha256 and size.
2. **`cli.py backup <runs_dir> <dest>`** — copies every file under the
   namespace (skipping derived caches: `memory-index.json`), writes the
   MANIFEST, and verifies each copy's hash before reporting success.
3. **`cli.py restore <backup_dir> <dest>`** — copies back, verifying every
   file against the MANIFEST (mismatch → abort before touching the
   destination), then runs chain verification over every restored journal.
4. Derived state (memory index) is rebuilt on demand after restore — the
   restore report notes it.

## Contract
Restore is all-or-nothing: a single hash mismatch aborts without modifying
the destination. Backups contain everything needed; derived state is never
backed up because it can always be rebuilt.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) backup a namespace with runs + registry + approvals → restore
into a fresh destination → all chains verify and a run's journal is
byte-identical to the original; (2) a tampered backup file → restore aborts
and the destination is untouched; (3) derived caches are excluded from the
backup and rebuilt after restore.

## Guardrails
No compression/archives beyond plain copies (KISS; tar is future work).
Update `PROGRESS.md`.
