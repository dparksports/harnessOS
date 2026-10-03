# M27-2 — the-readable-cli-harness-story-receipt-explain

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m27/README.md`.

## Scope
Implement the M27-2 feature described in `prompts/m27/README.md`:
`harness story <run>` (the narrative), `harness receipt <run>` (the trust
receipt), and `harness explain <run> <intent>` (the one-sentence why) —
all respecting `--json` and the exit-code contract.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
