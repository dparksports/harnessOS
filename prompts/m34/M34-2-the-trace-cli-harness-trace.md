# M34-2 — the-trace-cli-harness-trace

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m34/README.md`.

## Scope
Implement the M34-2 feature described in `prompts/m34/README.md`:
`harness trace <run>` — prints the causal tree rooted at the given run
with each segment's outcome and spend, `--json` supported, exit-code
contract respected.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
