# M22-6 — close-out-fixture-only-register-empty-release-v2-2-0

## Context
Read `PROGRESS.md`, `docs/CAPABILITIES.md`, `prompts/m22/README.md`.

## Scope
Implement the M22-6 feature described in `prompts/m22/README.md`: close
out the milestone — the fixture-only register (paths proven only against
fixtures) is empty or each entry is gated with a documented simulated
mode; PROGRESS.md carries the M22 record; release v2.2.0 tagged; all
demos green.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
