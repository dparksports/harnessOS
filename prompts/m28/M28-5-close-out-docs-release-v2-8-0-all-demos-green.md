# M28-5 — close-out-docs-release-v2-8-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m28/README.md`.

## Scope
Implement the M28-5 feature described in `prompts/m28/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the fleet section,
PROGRESS.md carries the M28 record, the limitations register is updated
(single-node is no longer absolute), release v2.8.0 tagged, all demos
green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
