# M44-0-the-tour-command-guided-stops-sandboxed-self-cleaning

## Context
Read `PROGRESS.md`, `prompts/m44/README.md`.

## Scope
Implement the M44-0 feature described in `prompts/m44/README.md`: `harness tour` creates a temp project, runs each stop through the CLI, prints the narration, and removes the sandbox at the end.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
