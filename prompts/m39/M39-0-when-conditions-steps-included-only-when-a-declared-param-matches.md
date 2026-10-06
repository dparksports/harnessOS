# M39-0 — when-conditions-steps-included-only-when-a-declared-param-matches

## Context
Read `PROGRESS.md`, `src/scheduler.py` (_build_steps), `src/manifest.py`,
`prompts/m39/README.md`.

## Scope
Implement the M39-0 feature described in `prompts/m39/README.md`: a
manifest step may declare `when: {param, equals|in}` — the step is
included only when the run's declared input matches. Conditions are
evaluated at plan time against declared params only (no runtime
surprises), and the inputs declaration must include the referenced
param.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
