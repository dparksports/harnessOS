# M26-4 — the-certification-harness-live-or-simulated-vendor-check-with-journal-evidence

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` (limitation 1), `prompts/m26/README.md`.

## Scope
Implement the M26-4 feature described in `prompts/m26/README.md`:
`demo/certification.py` runs the vendor check suite — turn + usage +
cost, transient retry, judge verdict with mode, a governed agent run,
park/resume — against the real provider when env is configured and
against the fixture otherwise; it prints CERTIFIED with the journal
references, or explicitly refuses to certify with the failed check.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
