# M42-3-the-gc-demo

## Context
Read `PROGRESS.md`, `prompts/m42/README.md`, `demo/`.

## Scope
Implement the M42-3 feature described in `prompts/m42/README.md`: a demo where orphaned artifacts are collected to trash, referenced ones survive, and a pinned artifact is immune.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
