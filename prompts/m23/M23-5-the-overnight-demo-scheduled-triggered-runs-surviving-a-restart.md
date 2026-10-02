# M23-5 — the-overnight-demo-scheduled-triggered-runs-surviving-a-restart

## Context
Read `PROGRESS.md`, `prompts/m23/README.md`, `demo/`.

## Scope
Implement the M23-5 feature described in `prompts/m23/README.md`: a demo
where (1) a schedule fires a governed run, (2) a file trigger wakes a run
with the file's event as params, (3) a run parks on an event and the
watch loop is destroyed and REBUILT (simulating a restart) before the
event fires — the rebuilt loop resumes the parked run with journaled
redelivery, and (4) an unattended run that asks is fail-closed denied.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
