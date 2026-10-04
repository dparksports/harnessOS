# M29-5 — close-out-docs-release-v2-9-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m29/README.md`.

## Scope
Implement the M29-5 feature described in `prompts/m29/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the assurance section,
PROGRESS.md carries the M29 record, release v2.9.0 tagged, all demos
green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
