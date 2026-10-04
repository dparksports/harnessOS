# M35-1 — derived-indexes-query-accelerators-built-and-verified-as-artifacts

## Context
Read `PROGRESS.md`, `src/registry.py`, `prompts/m35/README.md`.

## Scope
Implement the M35-1 feature described in `prompts/m35/README.md`: a
derived index (type->seq positions, run->positions) built from a
journal, stored as a registry artifact with a content hash of the
source journal so staleness is detectable; queries use the index when
fresh and rebuild when stale.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
