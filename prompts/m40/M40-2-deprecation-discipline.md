# M40-2 — deprecation-discipline

## Context
Read `PROGRESS.md`, `prompts/m40/README.md`.

## Scope
Implement the M40-2 feature described in `prompts/m40/README.md`: the
legacy `harnessos` entry point prints a deprecation notice pointing to
`harness` (still fully functional); the notice is one line, on stderr,
and documented in the changelog.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
