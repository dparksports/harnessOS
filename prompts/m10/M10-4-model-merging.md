# M10-4 — Model composition: adapter merging behind the gate

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m10/README.md`. M3-5 deferred
merging. Now: two adapters over the same base merge into a new gated
artifact.

## Scope
1. **New intent**: `model.merge {base_name, adapter_names: [str...],
   merged_name, suite_name, weights: [float...]}` — weights default equal;
   admitted iff `allow_train`/eval authority holds for the caller on EVERY
   input adapter and every adapter is verified (monitor checks via
   `model_access`).
2. **Effector**: merged weights = weighted average of the adapters' weights
   (linear soup for the linear backend); publishes a `model` artifact with
   lineage = all adapter ids, gate = declared suite.
3. **The merged model passes the full gate**: eval against the declared
   suite — the union regression checks apply (both parents' datasets in the
   suite is the operator's responsibility; the demo shows a suite covering
   both).
4. **Registry**: merge lineage is explicit — `parents` = adapter ids, and
   each adapter's lineage chain remains addressable.

## Contract
Merging is composition, not escape: the merged artifact is born quarantined
and must pass its declared gate like anything else.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) two verified adapters over one base merge; the merged model
predicts within tolerance on both adapters' datasets; (2) merging with an
unverified adapter denied; (3) merge lineage addressable end to end.

## Guardrails
No new dependencies. Update `PROGRESS.md`.
