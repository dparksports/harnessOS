# M26-2 — journaled-run-specs-parked-runs-resume-without-re-supplying-the-spec

## Context
Read `PROGRESS.md`, `src/scheduler.py`, `src/agent.py`,
`prompts/m26/README.md`.

## Scope
Implement the M26-2 feature described in `prompts/m26/README.md`: canned
run specs persist their steps in the run.started payload, so
`resume_event` reconstructs a parked run's spec from the journal alone —
no caller-supplied specs after a restart (provider-model runs still
require the caller; the journal records the model kind either way).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
