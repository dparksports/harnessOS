# M33-2 — tls-serve-wraps-the-listener

## Context
Read `PROGRESS.md`, `src/server.py`, `prompts/m33/README.md`.

## Scope
Implement the M33-2 feature described in `prompts/m33/README.md`:
`serve_many(..., tls_cert=, tls_key=)` wraps the HTTP listener in TLS;
a helper generates a self-signed development certificate; plaintext
remains the default for localhost dev, and the mode is journaled.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
