# M21-3 — audit-completeness-double-fetch-visibility-claim-redundancy-eval-data-hash

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` (O4, O5, O6), `prompts/m21/README.md`.

## Scope
Implement the M21-3 feature described in `prompts/m21/README.md`: at-least-once
redelivery must be visible in the journal (O4); remove the `_journal_claim`
redundancy or document why it stays (O5); eval facts must carry the content
hash of their training data (O6). Each with a test.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
