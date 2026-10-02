# M23-6 — close-out-release-v2-3-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m23/README.md`.

## Scope
Implement the M23-6 feature described in `prompts/m23/README.md`: close
out the milestone — PROGRESS.md carries the M23 record,
`docs/CAPABILITIES.md` gains the time section, release v2.3.0 tagged,
all demos green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
