# harnessOS Milestone 36 — Prompt Chain (the attestation OS)

Six work orders (M36-0 … M36-5). Thesis: **the books can be proven to a
stranger — Merkle roots over journal segments, inclusion proofs for any
record, and an external verifier with no OS dependencies.**

Everything before this proves things to the OS itself. M36 proves the
ledger to the OUTSIDE: an auditor receives a signed root manifest and a
per-record inclusion proof, and can verify both with three dozen lines
of independent code.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M36-0 | Merkle roots over journal segments (fixed-size leaves) | — |
| M36-1 | Inclusion proofs: verify any record against a root | M36-0 |
| M36-2 | Attestation manifests: signed root artifacts in the registry | M36-1 |
| M36-3 | The external verifier: a standalone script, stdlib only | M36-1 |
| M36-4 | The attestation demo: attest, verify inside, verify outside, detect tampering | M36-3 |
| M36-5 | Close-out: docs, release v3.6.0, all demos green | all |
