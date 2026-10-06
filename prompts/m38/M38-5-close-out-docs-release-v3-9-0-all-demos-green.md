# M38-5 — close-out-docs-release-v3-9-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m38/README.md`.

## Scope
Implement the M38-5 feature described in `prompts/m38/README.md`: close
out the milestone — `docs/CAPABILITIES.md` gains the economy section,
PROGRESS.md carries the M38 record, release v3.9.0 tagged, all demos
green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
