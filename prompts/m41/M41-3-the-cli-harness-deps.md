# M41-3-the-cli-harness-deps

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m41/README.md`.

## Scope
Implement the M41-3 feature described in `prompts/m41/README.md`: `harness deps <name> [--dependents]` with `--json` and the exit-code contract.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
