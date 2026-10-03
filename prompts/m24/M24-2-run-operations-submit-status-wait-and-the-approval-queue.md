# M24-2 — run-operations-submit-status-wait-and-the-approval-queue

## Context
Read `PROGRESS.md`, `src/cli.py` (approvals), `prompts/m24/README.md`.

## Scope
Implement the M24-2 feature described in `prompts/m24/README.md`:
`harness run submit` (goal + capability flags, canned or provider model),
`harness run status <id>` (outcome, tokens, cost from the journal),
`harness run list`, and the approval queue commands
`harness approvals list|decide` for the human ask flow.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
