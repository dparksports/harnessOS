# M27-3 — the-project-report-harness-report-a-digest-a-non-technical-stakeholder-reads

## Context
Read `PROGRESS.md`, `src/harness_cli.py`, `prompts/m27/README.md`.

## Scope
Implement the M27-3 feature described in `prompts/m27/README.md`:
`harness report` — a plain-language digest of the whole project since a
point in the journal or the last N days: what ran and finished, what was
refused and why, which decisions a human made, total spend, and the
seal statement (all journals verified). Available as `--json` for
machines.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
