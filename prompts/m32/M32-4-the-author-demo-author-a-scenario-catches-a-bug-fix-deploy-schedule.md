# M32-4 — the-author-demo-author-a-scenario-catches-a-bug-fix-deploy-schedule

## Context
Read `PROGRESS.md`, `prompts/m32/README.md`, `demo/`.

## Scope
Implement the M32-4 feature described in `prompts/m32/README.md`: a demo
where an author scaffolds an agent, deploys it, schedules it; a v2
changes behavior in a way a scenario catches (deploy refused); the fix
passes the suite and deploys; rollback returns to v1 behavior; the
schedule runs the deployed agent.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
