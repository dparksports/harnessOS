# M27-1 — plain-language-decisions-every-denial-ask-and-approval-as-one-honest-sentence

## Context
Read `PROGRESS.md`, `src/policy.py` (explain_decision),
`prompts/m27/README.md`.

## Scope
Implement the M27-1 feature described in `prompts/m27/README.md`: a pure
`sentence(why)` that turns an explain_decision result into one honest
sentence — naming the intent, the outcome, and the true source (a
capability, a policy rule with its reason, a human decision, or the
default monitor branch) without jargon. Cover every source type with
tests.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
