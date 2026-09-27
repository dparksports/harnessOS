# M8-0 — Snapshot and compaction

## Context
Read `PROGRESS.md`, `SPEC.md` (v7), `prompts/m8/README.md`. Journals grow
without bound. This prompt adds **compaction**: rewrite a journal's head into
a single verified snapshot record, archive the original — nothing is lost,
everything stays replayable.

## Scope
1. **SPEC v8 (additive)** — a new record type `journal.snapshot {covers_seq,
   archived_path, digest}`: the digest is `sha256:` of the canonical bytes of
   the archived segment. A compacted journal = `[run(s) metadata records kept
   simple: the snapshot record]` + the tail after `covers_seq`. Archives are
   stored at `<journal>.archive-<n>.jsonl` and must verify as chains
   themselves.
2. **`Ledger.compact(keep_tail=0)`**: verifies the current chain, writes the
   archive file (records 0..N-keep_tail-1 verbatim), appends the
   `journal.snapshot` record, then rewrites the live file as
   `[snapshot record] + tail records` (re-chained: seq renumbered, prev/hash
   recomputed). The rewrite is atomic-ish: write to `<path>.new`, fsync,
   rename over.
3. **Replay honesty**: a compacted journal still replays — consumers that
   need full history read the archives (the snapshot record names them).
4. **CLI**: `cli.py compact <journal> [--keep-tail N]` — verifies, compacts,
   prints before/after sizes.

## Contract
Nothing is deleted — archived segments are verified chains. A compacted
journal must pass `verify_chain` and every downstream consumer
(replay/resume/audit) must behave identically for the tail it covers.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a 100-record journal compacts to 1 snapshot + tail; the
archive verifies as a chain and contains the original records verbatim;
(2) resume after compaction works (a run journal mid-flight compacts, the
run resumes from the tail); (3) compacting twice archives incrementally;
(4) the audit CLI renders a compacted journal (snapshot line names the
archive).

## Guardrails
The snapshot record's digest binds the archive — a tampered archive is
detectable. Update `PROGRESS.md`.
