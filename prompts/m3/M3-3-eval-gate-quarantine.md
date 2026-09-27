# M3-3 — Eval suites, the gate, and quarantine

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m3/README.md`. Models now get trained;
nothing decides whether they may be *used*. This prompt is the verification
stage: **an unverified model is quarantined — usable only by its creator until
it passes its declared gate.**

## Scope
1. **SPEC v3 addition**:
   - `eval_suite` artifact content: `{"checks": [{"dataset_name": str,
     "max_error": float}...]}` — a suite is a list of dataset thresholds.
   - `eval_report` artifact content: `{"model_id": str, "results":
     [{"dataset_name", "max_error", "threshold", "passed"}], "passed": bool}`.
   - New intent: `eval.run {model_name, suite_name}` — admitted iff
     `allow_eval: true`. The effector computes each check (max error of the
     model over the suite's registered datasets), publishes the
     `eval_report` (lineage: [model_id]), and journals the receipt.
   - **Gate status**: `Registry.gate_status(model_name) -> "verified" |
     "quarantined"` — verified iff a published model declares a gate and the
     latest eval_report for it (from that suite) has `passed: true`.
   - **Quarantine enforcement**: new intent `model.infer {model_name, x}`.
     The monitor stays pure: `RunManager` injects a `model_access` map into
     run capabilities at submit time — computed from the registry:
     `"verified"` for gated-and-passed models, `"creator"` when
     `created_by == run_id`, absent otherwise. The monitor admits iff
     `model_access.get(model_name)` is `"verified"` or `"creator"`, else
     denies with reason `model quarantined`.
2. Effector inference: load model weights, return
   `{kind: "model_infer", model_name, x, y}`.

## Contract
The monitor never reads the registry — purity preserved by capability
injection at the scheduler boundary. Eval reports are artifacts: versioned,
content-addressed, lineage-linked like everything else.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) the creating run can infer with its own unverified model;
(2) a *different* run with the same `model_access`-less capabilities is denied
`model quarantined`; (3) after a passing `eval.run`, the other run's inference
is admitted; (4) a failing report (bad threshold) leaves the model
quarantined; (5) `gate_status` flips verified only on the latest passing
report.

## Guardrails
Quarantine is denial at the monitor, not convention. No new dependencies.
Update `PROGRESS.md`.
