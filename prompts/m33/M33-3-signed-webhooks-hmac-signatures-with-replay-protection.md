# M33-3 — signed-webhooks-hmac-signatures-with-replay-protection

## Context
Read `PROGRESS.md`, `src/webhooks.py`, `prompts/m33/README.md`.

## Scope
Implement the M33-3 feature described in `prompts/m33/README.md`:
webhook deliveries carry an HMAC signature over (body, timestamp);
receivers verify the signature and reject stale timestamps (replay
protection); verification failures are journaled, valid deliveries
flow to triggers as before.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
