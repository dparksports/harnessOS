# M30-1 — the-version-contract-changelog-semver-discipline-per-release-migration-registration

## Context
Read `PROGRESS.md`, `src/migrations.py`, `prompts/m30/README.md`.

## Scope
Implement the M30-1 feature described in `prompts/m30/README.md`:
`CHANGELOG.md` reconstructed from the build journal (v1.0.0 → v3.0.0);
the release discipline written down (what earns a major/minor/patch);
and every release's journal migrations registered in an ordered,
version-tagged table so an old journal names exactly the transforms it
needs.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
