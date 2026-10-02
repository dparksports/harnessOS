# M21-6 — close-out-audit-md-zero-open-items-release-v2-1-1

## Context
Read `PROGRESS.md`, `docs/AUDIT.md`, `prompts/m21/README.md`.

## Scope
Implement the M21-6 feature described in `prompts/m21/README.md`: close out
the milestone — `docs/AUDIT.md` shows zero open items (fixed or waived),
PROGRESS.md carries the M21 record, release v2.1.1 tagged, all demos green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
