# M24-0 — the-harness-entrypoint-one-cli-subcommands-json-mode

## Context
Read `PROGRESS.md`, `SPEC.md`, `src/cli.py`, `prompts/m24/README.md`.

## Scope
Implement the M24-0 feature described in `prompts/m24/README.md`: consolidate
the CLI into a single `harness` entrypoint (`src/harness_cli.py`, wired as
a console script) with subcommands per the M24 chain, consistent exit
codes (0 ok, 1 usage, 2 failure), and a global `--json` flag that emits
machine-readable output for every command.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
Existing `src/cli.py` behavior stays importable for compatibility.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
