# harnessOS Milestone 34 — Prompt Chain (the observatory)

Six work orders (M34-0 … M34-5). Thesis: **every effect is traceable to
its cause across runs and nodes — one id threads the whole story, with
time and money attributed per segment.**

Spawns, forks, and dispatches are causal events; until now they linked
one hop. M34 threads a trace id through the whole causal tree so any
run can answer: what caused this, what did it cause, and what did the
whole branch cost?

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M34-0 | Trace identity: causal links carry a trace id and parent run | — |
| M34-1 | The trace query: `trace.follow` reconstructs the causal tree | M34-0 |
| M34-2 | The trace CLI: `harness trace <run>` — tree, outcomes, spend | M34-1 |
| M34-3 | Trace attribution: latency and cost per segment | M34-1 |
| M34-4 | The observatory demo: spawn tree + dispatched remote run, one trace | M34-2 |
| M34-5 | Close-out: docs, release v3.4.0, all demos green | all |
