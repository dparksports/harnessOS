# M7-1 — Turn memoization: identical context, identical response, free

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m7/README.md`. The biggest prefill
waste is re-asking identical questions. This prompt adds a **turn cache**:
keyed by (model identity, canonical context hash), journaled, cross-run.

## Scope
1. **SPEC v7 (additive)** — `model.turn` payloads gain `"cached": bool`;
   cached turns carry `usage` zeros (the provider was never called).
2. **`src/turncache.py`** — `TurnCache(runs_dir)`: `get(key)`, `put(key,
   response)`; stored at `runs/turn-cache.json` (derived state, rebuildable —
   the cache is a perf detail, not truth). Key = `sha256:` of canonical
   `{model_name, context}`.
3. **Agent loop**: when a `cache_policy` capability is enabled, before
   calling the model, compute the key; on hit, journal the model.turn with
   `cached: true` and zero usage and use the stored response; on miss, call
   the model and `put`. The CannedModel path caches too (determinism
   preserved: identical context → identical response by definition).
4. Registry-backed (optional): `cache_policy: {"persist": true}` stores the
   cache into the registry as a `turn_cache` artifact so OTHER runs reuse it.

## Contract
The cache never changes WHAT the model would have said — only whether the
provider is called. Identical context bytes are the entire key.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) two runs with identical goal/context and the cache enabled →
the second run's model turns are `cached: true` with zero usage; (2) a
context change (different goal) misses; (3) without the policy, zero cache
records (M0 behavior unchanged); (4) byte-identical determinism test still
passes with caching enabled.

## Guardrails
No partial-prefix matching (exact context hash only — correctness over
cleverness). Update `PROGRESS.md`.
