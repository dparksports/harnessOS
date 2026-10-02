# M21-5 — the-verification-suite-chaos-all-demos-green-waiver-register

## Context
Read `PROGRESS.md`, `docs/AUDIT.md`, `prompts/m21/README.md`.

## Scope
Implement the M21-5 feature described in `prompts/m21/README.md`: run the
full suite, the chaos matrix, and every demo; write the waiver register —
any item not fixed gets a written rationale, owner, and re-check milestone.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
