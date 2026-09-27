# M8-4 — Doctor and stats: the operator's complete view

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m8/README.md`. Operations means
knowing the system is healthy without opening files. This prompt adds the
two commands an operator actually runs at 3 a.m.

## Scope
1. **`cli.py doctor [runs_dir]`** — verifies every component and prints a
   PASS/FAIL line each: every `journal.jsonl` (chain), every
   `registry.journal.jsonl`, the system journal, approval files (parseable
   JSON), the artifact store (files exist for referenced refs in a sampled
   set), disk free space. Exit 0 iff all PASS; failures name the file and
   the first offending seq.
2. **`cli.py stats [runs_dir]`** — per journal: record count, size, date
   range; system-wide: total runs by outcome, total tokens, cache hit rate
   (cached turns / model turns), claims by verdict, facts count; projects
   listed with their totals.
3. Both commands are **read-only** — they never write, not even caches
   (the memory index is rebuilt in-memory only for stats).

## Contract
Doctor is the fast path to "is it broken and where"; stats is the fast path
to "what did it cost and do". Neither decides anything.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) doctor on a healthy namespace → exit 0, all PASS lines;
(2) doctor on a namespace with a corrupted journal → exit 1 naming the file
and seq; (3) stats reports correct run/token/claim counts against
hand-built fixtures; (4) both commands never modify the namespace (mtimes
unchanged).

## Guardrails
No new dependencies; no network. Update `PROGRESS.md`.
