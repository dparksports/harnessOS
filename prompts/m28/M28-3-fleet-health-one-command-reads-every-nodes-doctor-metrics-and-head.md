# M28-3 — fleet-health-one-command-reads-every-nodes-doctor-metrics-and-head

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `src/doctor.py`,
`prompts/m28/README.md`.

## Scope
Implement the M28-3 feature described in `prompts/m28/README.md`:
`harness fleet status` reads every known node's manifest, runs the
doctor, and reports head sequence and journal health per node, with
`--json` support; a broken node is reported, never hidden.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
