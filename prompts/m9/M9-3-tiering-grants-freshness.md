# M9-3 — Real-model tiering, caller grants, file freshness

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` items #7, #5, #10, `prompts/m9/README.md`.

## Scope
1. **#7 — real-model tiering**: `OpenAICompatModel` gains `model_for(tier)`:
   constructed with two optional endpoint configs (`model_name` for complex,
   `routine_model_name` + optional `routine_base_url`/`routine_api_key`
   falling back to the main endpoint). The agent's tier dispatch then works
   for real providers. Fixture-server tests prove both tiers resolve.
2. **#5 — caller-grant merge**: `run_workflow` gains
   `caller_capabilities=None`; the supervisor's capabilities are the
   manifest's `capabilities_required` **merged with the intersection of the
   caller's grants** (a manifest can never exceed what the caller holds —
   the monitor still enforces). Tests: caller without a grant → workflow
   step denied; caller with the grant → step runs.
3. **#10 — file-external freshness**: readonly replay freshness re-observes
   `allow_read_paths` files (hash vs the fact content hash recorded at
   fetch time), not just web URLs.

## Contract
Tiering never changes what a step does; grants only narrow; freshness is
content-hash based.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) two fixture endpoints serve different responses → the tiered
canned/real hybrid dispatches per policy; (2) an OpenAICompatModel built
with a routine fallback endpoint resolves `model_for` for both tiers;
(3) caller-grant narrowing denies an undeclared workflow step; (4) a changed
external file invalidates a readonly replay.

## Guardrails
No new dependencies. Update `PROGRESS.md` + `docs/AUDIT.md`.
