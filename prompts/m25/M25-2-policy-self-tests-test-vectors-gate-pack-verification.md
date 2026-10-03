# M25-2 — policy-self-tests-test-vectors-gate-pack-verification

## Context
Read `PROGRESS.md`, `src/registry.py`, `prompts/m25/README.md`.

## Scope
Implement the M25-2 feature described in `prompts/m25/README.md`: every
policy pack carries test vectors ({intent, expect: admit|deny|ask});
publishing a pack runs its own vectors through evaluate_policy and
refuses to register a pack whose vectors fail. The gate flows through the
registry (born quarantined, verified only when vectors pass).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
