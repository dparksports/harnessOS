# M1-4 — The profiler: attribution before optimization

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m1/README.md`. M1-3 put token usage on
every turn; nothing *attributes* it. This prompt is efficiency Stage 1 of the
design: you cannot make runs cheaper until you can say where every token went.

## Scope
1. **Section markers (additive)**: `src/context.py` labels the context block's
   sections (`[GOAL]`, `[CAPABILITIES]`, `[HISTORY]`, `[RESULTS]`) so input
   tokens are attributable by category.
2. **`src/profiler.py`**: `profile_journal(records) -> report` — pure analysis:
   - totals: turns, tokens in/out, effects, denials;
   - input attribution by category (goal / capabilities / history / results)
     using the markers and each turn's `usage`;
   - **context growth per turn** (input tokens by turn index — the column that
     makes the O(N²) trend visible);
   - a `top_lever` line: the category growing fastest.
3. **CLI**: `src/cli.py` gains `profile <journal>` (read-only, exit 0), a text
   table — no charts yet.

## Contract
Analysis only. No optimization, no behavior change anywhere — this prompt
measures; the efficiency stages that follow will act on its output.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) profile a fixture journal → totals equal hand-computed sums;
(2) attribution: a run with one large fetch handle shows the `[RESULTS]`
category dominating, reported as `top_lever`; (3) context-growth column is
non-decreasing across turns; (4) `profile` on the M0 three-beats journal exits
0 (no usage fields → report says "no usage data" gracefully).

## Guardrails
Read-only; the profiler never writes journals or artifacts. Missing usage data
degrades gracefully (M0 journals predate it). Update `PROGRESS.md`.
