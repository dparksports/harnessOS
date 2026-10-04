# M36-1 — inclusion-proofs-verify-any-record-against-a-root

## Context
Read `PROGRESS.md`, `prompts/m36/README.md`.

## Scope
Implement the M36-1 feature described in `prompts/m36/README.md`:
`inclusion_proof(records, seq)` produces the sibling hash chain; a
32-line `verify_inclusion(record_hash, proof, root)` accepts or rejects
without seeing any other record. Tampered records always fail.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
