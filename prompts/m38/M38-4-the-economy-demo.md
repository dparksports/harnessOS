# M38-4 — the-economy-demo

## Context
Read `PROGRESS.md`, `prompts/m38/README.md`, `demo/`.

## Scope
Implement the M38-4 feature described in `prompts/m38/README.md`: a demo
where a budget artifact is set, runs burn spend, an over-budget run is
denied on the record naming the numbers, the forecast projects the
trend, and `harness spend` reads it all back.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
