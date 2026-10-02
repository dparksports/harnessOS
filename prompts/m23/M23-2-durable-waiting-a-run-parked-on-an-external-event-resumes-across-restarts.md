# M23-2 — durable-waiting-a-run-parked-on-an-external-event-resumes-across-restarts

## Context
Read `PROGRESS.md`, `src/agent.py` (ask queue / run.waiting),
`prompts/m23/README.md`.

## Scope
Implement the M23-2 feature described in `prompts/m23/README.md`: a run can
park itself on an external event (`run.wait` with a named event id); the
watch loop resumes parked runs when the event fires — including after a
full process restart, with the resume journaled as redelivery (M21-4
semantics).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
