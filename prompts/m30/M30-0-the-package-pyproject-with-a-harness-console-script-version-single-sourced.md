# M30-0 — the-package-pyproject-with-a-harness-console-script-version-single-sourced

## Context
Read `PROGRESS.md`, `pyproject.toml`, `src/harness_cli.py`,
`prompts/m30/README.md`.

## Scope
Implement the M30-0 feature described in `prompts/m30/README.md`: the
package installs with `pip install .` — metadata, dependencies (numpy,
requests), and a `harness` console-script entry point; the version lives
in exactly one place and every surface (CLI banner, metrics, docs)
reads it from there.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
