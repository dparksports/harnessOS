# M3-4 — Adapters: incremental training with regression gates

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m3/README.md`. Incremental training on
a base model — the copy-on-write rule: **the base is immutable; the fine-tune
is a lineage-linked delta that must not lose what the base knew.**

## Scope
1. **SPEC v3 addition**:
   - `adapter` artifact content: `{"parent_id": str, "weights": {"w": float,
     "b": float}}` — the tuned weights plus the parent reference; the parent
     model artifact is untouched (content addressing makes mutation
     impossible; the delta interpretation is lineage).
   - New intent: `train.finetune {parent_name, dataset_name, adapter_name,
     epochs, lr, checkpoint_every}` — admitted iff `allow_train: true`, the
     dataset is granted, and the parent's `model_access` is `"verified"` or
     `"creator"` (you can only extend a model you may use).
   - The train run starts from the parent's weights (not zeros); on
     completion publishes an `adapter` artifact with lineage
     `[parent_id]` and gate `{suite_name}`.
   - **Regression gate**: the declared suite must include a check against the
     parent's original training dataset — the catastrophic-forgetting check.
     An adapter whose report fails *any* check stays quarantined like any
     unverified artifact.
   - Inference through an adapter: `model.infer {model_name: <adapter_name>}`
     — effector loads adapter, resolves `parent_id` weights as the starting
     point, applies the adapter's tuned weights (toy: the tuned weights *are*
     the effective weights; lineage records the derivation).
2. `model_access` injection covers adapters: `"verified"` only after a
   passing report on the adapter's declared gate.

## Contract
The parent artifact is never rewritten — its id is its identity. Fine-tuning
is a *new* artifact in the lineage DAG, admitted like every effect.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) fine-tune base A (y=2x+1) on shifted data (y=3x+2) → the
adapter's weights track the new data (max error on new dataset < 0.05) while
the parent's artifact bytes are unchanged; (2) the adapter is quarantined for
other runs until its report passes a suite that includes the base-dataset
regression check; (3) a suite without the regression check that passes does
**not** verify the adapter if the declared gate requires it (gate names the
suite; the suite must contain a check on the parent's dataset — assert the
registry rejects a gate whose suite lacks a base-data check at publish time
with reason in the receipt… implement: `Registry.register` validates
adapter gates against suite content and raises `ValueError` on a
regression-less suite); (4) inference through the adapter reflects tuned
weights.

## Guardrails
Adapters of adapters are allowed (lineage chains), still depth-limited by
`allow_spawn`-style stripping? No — adapters are artifacts, not runs; chain
length is bounded only by budgets. Update `PROGRESS.md`.
