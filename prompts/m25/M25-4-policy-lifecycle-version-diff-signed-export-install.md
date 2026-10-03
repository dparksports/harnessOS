# M25-4 — policy-lifecycle-version-diff-signed-export-install

## Context
Read `PROGRESS.md`, `src/registry.py` (export_package/install_package),
`prompts/m25/README.md`.

## Scope
Implement the M25-4 feature described in `prompts/m25/README.md`: packs
are versioned artifacts; a `diff_packs(a, b)` shows rule-level changes;
packs travel the existing checksum-verified, signature-enforced
export→install bridge; installing a pack whose vectors fail is refused
on the receiving side too.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
