# M33-1 — api-versioning-and-per-token-rate-limits

## Context
Read `PROGRESS.md`, `src/server.py`, `prompts/m33/README.md`.

## Scope
Implement the M33-1 feature described in `prompts/m33/README.md`: the
API is versioned (`/v1/...` paths, version in every response header);
per-token rate limits (requests per window) are enforced and exceeded
requests are rejected with 429 and a Retry-After — limits and rejections
journaled, never silent.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
