# M24-3 — observability-journal-verify-tail-doctor-metrics-dashboard

## Context
Read `PROGRESS.md`, `src/cli.py`, `src/doctor.py`, `src/metrics.py`,
`prompts/m24/README.md`.

## Scope
Implement the M24-3 feature described in `prompts/m24/README.md`:
`harness journal verify [run]` (chain check, exit 2 on break),
`harness journal tail [run] [-n N]`, `harness doctor`,
`harness metrics`, and `harness dashboard` (the improvement dashboard,
text or `--json`).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
