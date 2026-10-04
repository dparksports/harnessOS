# M32-2 — deployment-and-versions-deploy-diff-rollback-schedules-reference-deployed-agents

## Context
Read `PROGRESS.md`, `src/registry.py`, `src/schedules.py`,
`prompts/m32/README.md`.

## Scope
Implement the M32-2 feature described in `prompts/m32/README.md`:
deploying an agent artifact records its version and content address;
re-deploying with changed behavior requires the scenario suite to pass
for the NEW version; `diff_agents` shows goal/capability changes;
rollback re-points at a prior verified version; schedules and triggers
may reference `agent:<name>` goals and run the deployed artifact.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
