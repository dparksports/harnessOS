# M35-2 — the-query-cli-harness-journal-query

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m35/README.md`.

## Scope
Implement the M35-2 feature described in `prompts/m35/README.md`:
`harness journal query [--type T] [--run R] [--since TS] [--until TS]
[--trace T] [--has k=v] [--count]` over the system journal or a run's
journal, `--json` supported.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
