# M32-5 — close-out-docs-release-v3-2-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m32/README.md`.

## Scope
Implement the M32-5 feature described in `prompts/m32/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the authoring section,
PROGRESS.md carries the M32 record, release v3.2.0 tagged, all demos
green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
