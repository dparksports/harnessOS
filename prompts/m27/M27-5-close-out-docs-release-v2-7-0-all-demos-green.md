# M27-5 — close-out-docs-release-v2-7-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m27/README.md`.

## Scope
Implement the M27-5 feature described in `prompts/m27/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the readable-OS
section, PROGRESS.md carries the M27 record, release v2.7.0 tagged, all
demos green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
