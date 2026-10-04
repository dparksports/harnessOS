# harnessOS Milestone 29 — Prompt Chain (the assault-proof kernel)

Six work orders (M29-0 … M29-5). Thesis: **the kernel does not fall over
— not on malformed journals, not on hostile intents, not after a million
records.**

The chaos matrix proved resume. M29 proves the rest of the kernel the
same systematic way: fuzzed journals are always detected or repaired,
hostile intents always get a decision (never an exception), and
sustained concurrent operation keeps the chain intact. The kernel's
final defense is that it is boring under attack.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M29-0 | Journal fuzzing: mutations are detected or repaired, never silent | — |
| M29-1 | Monitor property tests: every intent and capability shape gets a decision | — |
| M29-2 | Boundary hostility: injection and traversal tricks denied or safely contained | M29-1 |
| M29-3 | The soak: sustained concurrent append/compact/read with the chain intact | — |
| M29-4 | The assault demo: one gauntlet, one verdict | M29-0–3 |
| M29-5 | Close-out: docs, release v2.9.0, all demos green | all |
