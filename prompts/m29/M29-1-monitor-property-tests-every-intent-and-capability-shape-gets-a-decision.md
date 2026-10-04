# M29-1 — monitor-property-tests-every-intent-and-capability-shape-gets-a-decision

## Context
Read `PROGRESS.md`, `src/monitor.py`, `prompts/m29/README.md`.

## Scope
Implement the M29-1 feature described in `prompts/m29/README.md`: seeded
property tests that throw malformed intents and capability dicts (wrong
types, missing fields, hostile payloads, absurd sizes) at `decide` and
assert the invariant: the result is always a decision object
(admit/deny/ask with a reason), never an exception. The pure function
must be total.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
