# M30-4 — the-ship-demo-build-install-fresh-onboard-run-report

## Context
Read `PROGRESS.md`, `prompts/m30/README.md`, `demo/`.

## Scope
Implement the M30-4 feature described in `prompts/m30/README.md`:
`demo/ship_demo.py` — build the package, create a fresh venv, install,
then drive the entire day-1 story through the installed `harness`
binary only: init, submit, story, approval, schedule, report, backup —
printing SHIP DEMO: PASS from the installed artifact, not the repo.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
