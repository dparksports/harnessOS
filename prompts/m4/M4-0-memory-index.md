# M4-0 — The memory index (semantic memory)

## Context
Read `PROGRESS.md`, `SPEC.md` (v3), `prompts/m4/README.md`. Episodic memory
already exists — every run journal is an event log. What's missing is
**search across runs**. This prompt adds the index as *derived state*: it must
be rebuildable, byte-identically, from journals alone.

## Scope
1. **SPEC v4 (additive)** — the memory index is derived, never authoritative:
   stored at `runs/memory-index.json`, rebuildable from run journals. No new
   record types — the journals *are* the memory.
2. **`src/memory.py`** — `MemoryIndex`:
   - `index_journal(run_id, records)` — extracts documents: run goal, each
     effect (`intent kind + detail + outcome`), each denial, the final answer.
     Doc = `{run_id, seq, text}`.
   - `search(query, k=5)` — deterministic scoring: lowercase token overlap
     between query and doc text; ties broken by newer `seq` first. Returns
     `[{run_id, seq, snippet, score}]`.
   - `rebuild(runs_dir)` — walks every `runs/*/journal.jsonl`, reindexes,
     and produces a byte-identical index file for identical journal sets.
3. **CLI**: `src/cli.py search <query>` — prints top hits
   (`run=… seq=… score=… snippet`).

## Contract
The index is a cache with a rebuild guarantee — no truth lives in it. Pure
scoring, no external dependencies, no persistence format beyond JSON.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) index two journals; a query matching one run's effect text
ranks that run's hit first; (2) `rebuild` on the same journals produces a
byte-identical index file; (3) deleting the index and rebuilding restores it;
(4) empty journals → empty results, exit 0; (5) scoring is stable across
repeated calls.

## Guardrails
Stdlib only. Search never mutates journals. Update `PROGRESS.md`.
