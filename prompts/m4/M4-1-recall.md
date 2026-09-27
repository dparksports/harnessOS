# M4-1 — Recall as a syscall: the `[MEMORY]` section

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m4/README.md`. The index exists; agents
cannot see it yet. This prompt makes recall a **gated syscall** whose results
enter the context as a first-class section.

## Scope
1. **SPEC v4 addition** — new intent: `memory.recall {query, k?}` — admitted
   iff capabilities include `allow_memory: true`. The effector runs the index
   search and returns `{kind: "memory_recall", query, hits: [...]}` (hits
   capped at k, default 3).
2. **Context integration**: `build_context` gains a `[MEMORY]` section — when
   the caller passes `memory_hits`, the newest hits render as
   `run=<id> seq=<n>: <snippet>` lines; absent hits → empty section. Add
   `"[MEMORY]"` to the profiler's `MARKERS` so attribution covers it.
3. **Agent loop**: when `capabilities.allow_memory` is true, the loop runs one
   recall per turn (query = the goal) and passes the hits into
   `build_context`. The recall itself is journaled as a normal
   proposed/admitted/executed effect — memory reads are on the record too.

## Contract
Recall is read-only and derived — but it is still a syscall: proposed, decided,
executed, journaled. Capability-gated like everything else.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a run with `allow_memory` whose journal history includes a
prior indexed run shows a `[MEMORY]` section in its `model.turn` context, with
the expected hit snippet; (2) the recall effect appears in the journal
(proposed → admitted → executed); (3) a run *without* `allow_memory` has no
`[MEMORY]` section and no recall effects; (4) the profiler reports a
`[MEMORY]` category.

## Guardrails
Recall results enter context as handles-to-text (snippets are small by
construction; large content stays behind artifact refs per v0.2 rules).
Update `PROGRESS.md`.
