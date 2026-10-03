# M24-6 — close-out-docs-release-v2-4-0-all-demos-green

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m24/README.md`.

## Scope
Implement the M24-6 feature described in `prompts/m24/README.md`: close
out the milestone — README quickstart rewritten around the `harness` CLI,
`docs/CAPABILITIES.md` gains the operator section, PROGRESS.md carries
the M24 record, release v2.4.0 tagged, all demos green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
