# M26-5 — close-out-limitations-register-updated-release-v2-6-0

## Context
Read `PROGRESS.md`, `docs/AUDIT.md`, `prompts/m26/README.md`.

## Scope
Implement the M26-5 feature described in `prompts/m26/README.md`: close
out the milestone — the limitations register is rewritten (closed items
removed, remaining ones re-justified), PROGRESS.md carries the M26
record, release v2.6.0 tagged, all demos green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
