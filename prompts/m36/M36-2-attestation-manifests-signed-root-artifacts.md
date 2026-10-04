# M36-2 — attestation-manifests-signed-root-artifacts

## Context
Read `PROGRESS.md`, `src/registry.py`, `prompts/m36/README.md`.

## Scope
Implement the M36-2 feature described in `prompts/m36/README.md`:
`attest(journal_path, registry, signer)` computes the root manifest and
registers it as a signed attestation artifact (HMAC over the manifest
with the signer key); a manifest whose journal later changes is
detectably stale via the fingerprint.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
