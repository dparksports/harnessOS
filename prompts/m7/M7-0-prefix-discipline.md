# M7-0 — Prefix discipline and the prefix_share metric

## Context
Read `PROGRESS.md`, `SPEC.md` (v6), `prompts/m7/README.md`. Provider prompt
caches hit only when prefixes are byte-identical — so prefix stability is an
ABI contract. This prompt makes the contract measurable.

## Scope
1. **`src/profiler.py`**: `prefix_share(records) -> dict` — for consecutive
   `model.turn` contexts, compute the longest common prefix length as a
   fraction of the earlier context's length; report per-turn shares plus the
   mean. A share near 1.0 means provider caches will hit.
2. **Canonical audit**: `src/context.py` assembles sections in a fixed order
   with deterministic serialization (already true — assert it). Add
   `assert_stable(context_a, context_b)` — raises if identical journal state
   produces different context text (guards against accidental nondeterminism
   like dict-order leakage).
3. **CLI**: `profile` gains a `prefix share` column.

## Contract
Measurement only. No behavior change — the metric first, optimizations after.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) consecutive turns of a real run share > 60% prefix (sections
grow at the tail); (2) `assert_stable` passes for two assemblies from
identical state; (3) an artificially shuffled context fails it.

## Guardrails
Measurement only. Update `PROGRESS.md`.
