# M22-2 — numpy-trainer-convergence-harness-vs-toytrainer

## Context
Read `PROGRESS.md`, `src/trainer.py` (NumPyTrainer), `prompts/m22/README.md`.

## Scope
Implement the M22-2 feature described in `prompts/m22/README.md`: a
property-style convergence harness that runs NumPyTrainer and ToyTrainer
on a family of datasets (well-conditioned, ill-conditioned, noisy) and
asserts both converge within tolerance and agree on the fit; the harness
runs in the default suite.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
