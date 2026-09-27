# M7-2 — Model tiering: big.LITTLE for agent steps

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m7/README.md`. Most agent steps are
routine and do not need the frontier model. This prompt adds a deterministic
**tiering policy**: routine steps go to the small model, hard steps to the
large one — the big.LITTLE architecture for agents.

## Scope
1. **SPEC v7 addition** — a `model_policy` artifact:
   `{"routine": {"model": "small-name"}, "complex": {"model": "large-name"},
     "rule": {"max_context_tokens": N}}` — steps whose context (input
   estimate) is ≤ N are routine.
2. **`src/tiering.py`** (pure): `classify(context_tokens, policy) ->
   "routine" | "complex"`.
3. **Agent integration**: when capabilities declare `model_policy` (a
   registry name), the loop resolves BOTH models from the registry at turn
   time and dispatches per classification. `model.turn` payloads gain
   `"tier": "routine"|"complex"`. Usage metering and budgets are unchanged —
   tokens are tokens regardless of tier.
4. Works for `OpenAICompatModel` (two configured endpoints) and for canned
   runs via a `TieredCannedModel(routine_steps_model, complex_model)` — for
   determinism tests, the "small" model is a second canned script.

## Contract
Tiering never changes WHAT a step does — only WHO computes it. Classification
is a pure function of journaled state.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a run with `max_context_tokens: 1` sends every step to the
complex tier; (2) with a huge threshold, every step is routine (assert via
per-turn `tier` fields against the fixture servers' logs); (3) usage and
budget accounting are identical across tiers; (4) no policy → unchanged
behavior.

## Guardrails
No quality gates on tiering yet (that is a policy question for the operator).
Update `PROGRESS.md`.
