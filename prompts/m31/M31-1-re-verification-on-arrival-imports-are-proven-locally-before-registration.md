# M31-1 — re-verification-on-arrival-imports-are-proven-locally-before-registration

## Context
Read `PROGRESS.md`, `src/federation.py` (import_facts/import_skills),
`prompts/m31/README.md`.

## Scope
Implement the M31-1 feature described in `prompts/m31/README.md`:
federation imports stop being trusts — imported facts re-run their
verifier chain locally, imported skills must carry valid vectors or a
passing sandbox dry-run, and refusals are journaled with the reason.
An arrival that cannot be proven locally is quarantined, not installed.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
