# M30-3 — the-upgrade-path-a-v2-8-era-journal-migrates-and-verifies-under-the-new-release

## Context
Read `PROGRESS.md`, `src/migrations.py`, `src/doctor.py`,
`prompts/m30/README.md`.

## Scope
Implement the M30-3 feature described in `prompts/m30/README.md`: a
journal captured from an earlier release (pre-M23 record types, no
spec/redaction-era payloads) migrates cleanly under the registered
release table — additive transforms only — and the doctor verifies the
result; old demos' journals re-verify unchanged.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
