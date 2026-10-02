# M22-0 — provider-hardening-timeouts-retries-error-taxonomy-cost-journaling

## Context
Read `PROGRESS.md`, `SPEC.md`, `src/model.py` (OpenAICompatModel),
`prompts/m22/README.md`.

## Scope
Implement the M22-0 feature described in `prompts/m22/README.md`: the
OpenAI-compatible model client gains timeouts, bounded retries with
backoff, a classified error taxonomy (transient vs fatal), and per-turn
cost accounting journaled in the model turn payload.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
No network calls in tests — the client is exercised against a local
fixture server.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
