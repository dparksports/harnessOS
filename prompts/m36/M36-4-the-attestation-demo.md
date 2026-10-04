# M36-4 — the-attestation-demo

## Context
Read `PROGRESS.md`, `prompts/m36/README.md`, `demo/`.

## Scope
Implement the M36-4 feature described in `prompts/m36/README.md`: a demo
that attests a journal, verifies inclusion inside the OS AND via the
external verifier, and proves tampering detection (a modified record
fails its proof; a forged manifest fails the signature).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
