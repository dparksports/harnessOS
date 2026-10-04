# M33-4 — the-listening-demo

## Context
Read `PROGRESS.md`, `prompts/m33/README.md`, `demo/`.

## Scope
Implement the M33-4 feature described in `prompts/m33/README.md`: a demo
where one listener serves two workflows, an unknown name 404s on the
record, the versioned API reports itself, a token exceeding its rate
limit gets 429, a signed webhook triggers a run, and TLS mode serves
successfully to a client that trusts it.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
