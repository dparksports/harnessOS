# M34-0 — trace-identity-causal-links-carry-a-trace-id-and-parent-run

## Context
Read `PROGRESS.md`, `src/agent.py`, `src/scheduler.py`, `src/fleet.py`,
`prompts/m34/README.md`.

## Scope
Implement the M34-0 feature described in `prompts/m34/README.md`:
run.spawned, dispatch.sent/received, and run.forked payloads carry
trace_id (the causal root) and cause_run_id; child runs inherit the
trace; the enrichment is additive and journaled.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
