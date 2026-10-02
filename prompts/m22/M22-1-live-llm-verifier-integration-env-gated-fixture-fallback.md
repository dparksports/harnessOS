# M22-1 — live-llm-verifier-integration-env-gated-fixture-fallback

## Context
Read `PROGRESS.md`, `src/verifiers.py` (llm_judge), `prompts/m22/README.md`.

## Scope
Implement the M22-1 feature described in `prompts/m22/README.md`: the LLM
judge verifier runs against a real provider when
`HARNESSOS_LLM_URL`/`HARNESSOS_LLM_KEY` are set, and against recorded
fixtures otherwise; the mode is journaled in the verdict details and
tests cover both paths offline.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
No network calls in tests.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
