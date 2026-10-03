# M24-5 — the-operator-demo-a-full-day-1-workflow-through-the-cli

## Context
Read `PROGRESS.md`, `prompts/m24/README.md`, `demo/`.

## Scope
Implement the M24-5 feature described in `prompts/m24/README.md`: a demo
that drives the OS end to end through the CLI only — init, run submit,
approval decide, journal verify, metrics, schedule add + watch tick,
backup — asserting on `--json` output and exit codes, as an operator
would on day one.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
