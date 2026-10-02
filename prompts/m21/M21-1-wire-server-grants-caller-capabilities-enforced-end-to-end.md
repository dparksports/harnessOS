# M21-1 — wire-server-grants-caller-capabilities-enforced-end-to-end

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` (O1), `prompts/m21/README.md`.

## Scope
Implement the M21-1 feature described in `prompts/m21/README.md`: the HTTP
server's `caller_capabilities` must actually narrow the callee's grants
through to the monitor decision, with a test proving a remote caller cannot
escalate.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
