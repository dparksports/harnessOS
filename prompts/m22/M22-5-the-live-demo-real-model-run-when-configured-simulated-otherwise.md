# M22-5 — the-live-demo-real-model-run-when-configured-simulated-otherwise

## Context
Read `PROGRESS.md`, `prompts/m22/README.md`, `demo/`.

## Scope
Implement the M22-5 feature described in `prompts/m22/README.md`: one demo
that drives a real provider end to end (infer, judge, train on real
text embeddings is out of scope — keep to the toy trainer) when provider
env is configured, and runs the identical scenario against a local
fixture server otherwise; both modes PASS and the mode is printed.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
