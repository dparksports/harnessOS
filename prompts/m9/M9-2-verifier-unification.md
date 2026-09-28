# M9-2 — Verifier unification: the gate routed through facts

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` item #6, `prompts/m9/README.md`.

## Scope
1. **`Registry.gate_status`** re-expressed through the fact ledger: an
   artifact is `verified` iff a `fact` artifact exists whose content
   references the artifact id with `claim_kind: "model-gate"`, `suite_name`
   matching the artifact's gate, and `passed: true` — and no later report
   for the same pair has `passed: false`.
2. **`eval.run` publishes the fact** at report time (in addition to the
   eval_report artifact): claim_kind `model-gate`, model id, suite, verdict.
3. **Semantics preserved exactly**: the M3 gate tests must pass unchanged.
   `gate_status` remains pure over the registry's disk state.

## Contract
This is a refactor with an identical contract — no observable behavior
change beyond the fact artifacts now existing (additive).

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: gate facts exist after a passing eval; the fact ledger and
gate_status agree on verified/quarantined for every model in the registry.

## Guardrails
No behavior change. Update `PROGRESS.md` + `docs/AUDIT.md`.
