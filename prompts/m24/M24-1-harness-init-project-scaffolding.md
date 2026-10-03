# M24-1 — harness-init-project-scaffolding

## Context
Read `PROGRESS.md`, `prompts/m24/README.md`.

## Scope
Implement the M24-1 feature described in `prompts/m24/README.md`:
`harness init [dir]` creates a project — runs directory, a config file
(defaults for model endpoint, budgets, quiet hours), a sample workflow
manifest, and a first schedule — and `harness init` on an existing
project reports it and changes nothing unless `--force`.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
