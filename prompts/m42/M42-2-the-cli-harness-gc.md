# M42-2-the-cli-harness-gc

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m42/README.md`.

## Scope
Implement the M42-2 feature described in `prompts/m42/README.md`: `harness gc [--commit] [--pin name]` with `--json` and exit codes.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
