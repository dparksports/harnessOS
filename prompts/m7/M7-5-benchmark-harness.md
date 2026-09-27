# M7-5 — The benchmark harness and the regression gate

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m7/README.md`. Every optimization in
M7-0..M7-3 claims a number. This prompt makes those numbers a **gate**: a
standard task set, a committed baseline, and a regression test that fails if
cost per task rises.

## Scope
1. **`src/bench.py`** — `run_benchmark(runs_dir) -> report`: executes the
   standard task set (three fixed tasks: greeting-writes, fetch+report, and
   a memoized repeat) twice each — once with optimizations disabled (no
   cache/tiering policies) and once enabled — and returns per-task
   `{naive: profile, optimized: profile, decay_ratio}` via
   `learning.cost_curve`.
2. **CLI**: `cli.py bench [runs_dir]` — prints the table (task, naive
   tokens, optimized tokens, ratio) and writes `runs/bench-latest.json`.
3. **The gate**: `bench/tests` compare `runs/bench-latest.json` against a
   committed `bench-baseline.json` — task costs must not regress by more
   than 10%; the baseline is refreshed manually via
   `cli.py bench --save-baseline`.

## Contract
The benchmark's tasks are fixed code, not fixtures that drift. Optimizations
that only help when nothing changed are not optimizations.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) the full benchmark runs end-to-end with deterministic task
sets; (2) the memoized task shows decay_ratio < 0.5; (3) the prefix-stable
task shows prefix_share > 0.6 on the optimized side; (4) the regression gate
fails when a planted regression (baseline with implausibly low numbers)
differs by > 10%; (5) `--save-baseline` writes the file that then passes.

## Guardrails
The benchmark is deterministic end to end (canned models, no network beyond
localhost fixtures). Update `PROGRESS.md`.
