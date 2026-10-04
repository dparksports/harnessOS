# M37-4 — the-recovery-drill-demo

## Context
Read `PROGRESS.md`, `prompts/m37/README.md`, `demo/`.

## Scope
Implement the M37-4 feature described in `prompts/m37/README.md`:
`demo/recovery_drill.py` — every kill from M37-1–3 in sequence, each
ending with the rebuilt component and a verified ledger, one verdict:
RECOVERY DRILL: PASS.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
