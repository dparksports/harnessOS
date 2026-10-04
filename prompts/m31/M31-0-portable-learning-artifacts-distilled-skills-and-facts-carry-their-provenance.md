# M31-0 — portable-learning-artifacts-distilled-skills-and-facts-carry-their-provenance

## Context
Read `PROGRESS.md`, `src/auto.py` (auto_distill), `src/federation.py`,
`prompts/m31/README.md`.

## Scope
Implement the M31-0 feature described in `prompts/m31/README.md`:
distilled skills and published facts carry a provenance block — the
source runs' journal references, the node id, and the evidence that
earned verification — so a peer can re-verify instead of trusting.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
