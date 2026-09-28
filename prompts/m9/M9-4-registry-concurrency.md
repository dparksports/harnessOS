# M9-4 — Registry concurrency and scale

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` items #12, #13, `prompts/m9/README.md`.

## Scope
1. **Read/write lock**: `Registry` gains a class of its own `threading.RLock`
   held by `register` AND `_all_records` (reads share it) — no torn reads
   when a concurrent thread registers.
2. **Disk-truth instance cache**: `_all_records` caches the parsed records +
   the byte length read; on each call it reads only the tail past the cached
   length (append-only file) — O(new bytes) instead of O(file) — with the
   chain verified incrementally. Byte-identical results to a full re-read.
3. **Lookup memoization**: `by_id`/`by_name` memoize per instance, keyed by
   (artifact_id/name, registry length); invalidated by the incremental read.
4. **Concurrency test**: N threads registering distinct artifacts while M
   threads call `all()`/`by_name()` — zero torn reads, zero lost records,
   final count exact.

## Contract
Disk remains the truth; the cache is a view. Multi-instance correctness
(different processes) is unchanged — each still reads the file.

## Acceptance
```
bash scripts/test.sh   # green, including the concurrency stress test
```

## Guardrails
The chain is verified on every incremental read. Update `PROGRESS.md` +
`docs/AUDIT.md`.
