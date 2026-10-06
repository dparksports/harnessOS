# M39-5 — close-out-docs-release-v2026-10-5-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m39/README.md`.

## Scope
Implement the M39-5 feature described in `prompts/m39/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the engine section,
PROGRESS.md carries the M39 record, release **v2026.10.5** (the
calendar-versioned release) tagged, all demos green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
