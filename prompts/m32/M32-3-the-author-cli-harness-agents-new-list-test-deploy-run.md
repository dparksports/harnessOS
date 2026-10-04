# M32-3 — the-author-cli-harness-agents-new-list-test-deploy-run

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m32/README.md`.

## Scope
Implement the M32-3 feature described in `prompts/m32/README.md`:
`harness agents new <name>` (scaffolds a manifest file with a starter
scenario), `agents list`, `agents test <name>` (runs the scenario
suite, prints per-case verdicts), `agents deploy <name>`, and
`agents run <name> [--with k=v]` — all `--json`-capable with the
exit-code contract.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
