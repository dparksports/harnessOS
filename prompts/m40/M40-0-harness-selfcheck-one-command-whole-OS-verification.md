# M40-0 — harness-selfcheck-one-command-whole-OS-verification

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `src/doctor.py`,
`prompts/m40/README.md`.

## Scope
Implement the M40-0 feature described in `prompts/m40/README.md`:
`harness selfcheck` runs the whole-OS battery — every journal's chain
verified, budget artifacts parsed, index freshness sampled, version
reported — and prints one verdict with per-check evidence; `--json`
supported, exit 2 on any failure.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
