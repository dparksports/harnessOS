# M30-2 — the-install-smoke-fresh-venv-installed-script-day-1-flow-end-to-end

## Context
Read `PROGRESS.md`, `prompts/m30/README.md`.

## Scope
Implement the M30-2 feature described in `prompts/m30/README.md`: a test
that builds the package, installs it into a fresh venv, and drives the
day-1 flow through the INSTALLED `harness` script — init, run submit,
receipt, report, schedule — asserting the same behavior as the
repo-sourced CLI.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
