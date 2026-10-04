# M30-5 — close-out-docs-release-v3-0-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m30/README.md`.

## Scope
Implement the M30-5 feature described in `prompts/m30/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the shipping section,
PROGRESS.md carries the M30 record, release **v3.0.0** tagged, all demos
green, and the handoff documents point a brand-new session at the
shipped artifact.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
