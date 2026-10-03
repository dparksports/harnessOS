# M26-3 — chaos-proofing-for-provider-backed-runs

## Context
Read `PROGRESS.md`, `src/chaos.py`, `src/model.py`,
`prompts/m26/README.md`.

## Scope
Implement the M26-3 feature described in `prompts/m26/README.md`: the
chaos matrix runs against provider-backed (fixture-served) agent runs —
crash at every sequence position, resume, and assert the run converges
to the same answer with no diverged work.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
No external network in tests.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
