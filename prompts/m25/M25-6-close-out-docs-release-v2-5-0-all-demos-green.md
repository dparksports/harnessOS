# M25-6 — close-out-docs-release-v2-5-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m25/README.md`.

## Scope
Implement the M25-6 feature described in `prompts/m25/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the governance section,
PROGRESS.md carries the M25 record, release v2.5.0 tagged, all demos
green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
