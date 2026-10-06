# M38-3 — the-money-cli

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m38/README.md`.

## Scope
Implement the M38-3 feature described in `prompts/m38/README.md`:
`harness spend [--last N]` (per-run and total, `--json`), `harness
budget set <name> --tokens --cost`, `harness budget ls`, and the
forecast surfaced in `harness report`.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
