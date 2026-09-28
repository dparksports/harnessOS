# M9-5 — Package signing, static skill coverage, endpoint grants

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` items #3, #11, `prompts/m9/README.md`.

## Scope
1. **Package signing (HMAC)**: `Registry.sign_package(package, key) -> 
   signed package` adds `"signature": hmac_sha256(key, canonicalize(package
   minus signature field))`; `install_package` verifies the signature when
   `signing_key` is configured on the registry, rejects mismatch/absent.
   The key comes from an env var (`HARNESSOS_SIGNING_KEY`), never journaled.
2. **Static skill coverage**: `validate_manifest` resolves `skill` steps
   against the registry (optional `registry=` param) and requires the
   manifest's `capabilities_required` to cover the skill's
   `required_capabilities` — the same narrowing the monitor enforces at
   runtime, now checked before submission.
3. **Endpoint grants wiring** (`server.py`): the `grants` dict is applied to
   every served run's capabilities (merged over the manifest's declared
   caps), and `GET /health` reports `{status, manifest, grants}` so the
   operator can see what the endpoint is allowed to do.

## Contract
Signing proves integrity (who held the key produced these bytes); grants
prove authority. Neither is optional at the boundary.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a signed package installs; a package with a tampered
signature is rejected; an unsigned package is rejected when signing is
required; (2) a manifest whose skill needs `curl` but declares only `echo`
fails static validation; (3) `GET /health` reports the grants; a served run's
capabilities include the endpoint grants.

## Guardrails
The signing key never enters journals or logs. Update `PROGRESS.md` +
`docs/AUDIT.md`.
