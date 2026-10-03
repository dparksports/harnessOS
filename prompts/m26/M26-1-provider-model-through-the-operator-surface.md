# M26-1 — provider-model-through-the-operator-surface

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `src/model.py`,
`prompts/m26/README.md`.

## Scope
Implement the M26-1 feature described in `prompts/m26/README.md`:
`harness run submit --model provider` builds `OpenAICompatModel.from_env`
(failing with a clear usage error when env is absent); `--model fixture
<url>` aims at a local fixture for tests. Cost from the provider flows
into the journaled usage.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.
No external network in tests.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
