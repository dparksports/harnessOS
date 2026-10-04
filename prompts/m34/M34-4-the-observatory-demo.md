# M34-4 — the-observatory-demo

## Context
Read `PROGRESS.md`, `prompts/m34/README.md`, `demo/`.

## Scope
Implement the M34-4 feature described in `prompts/m34/README.md`: a demo
where a root run spawns two children (one of which dispatches a remote
leg), and one trace query renders the whole causal tree — local and
remote — with outcomes, durations, and spend per segment.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
