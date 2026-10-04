# M36-3 — the-external-verifier-standalone-stdlib-only

## Context
Read `PROGRESS.md`, `prompts/m36/README.md`.

## Scope
Implement the M36-3 feature described in `prompts/m36/README.md`:
`tools/verify_attestation.py` — a standalone, stdlib-only script that
takes the root manifest, a record line, and an inclusion proof, and
verifies membership with NO imports from the OS itself. An auditor's
machine needs nothing but Python.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
