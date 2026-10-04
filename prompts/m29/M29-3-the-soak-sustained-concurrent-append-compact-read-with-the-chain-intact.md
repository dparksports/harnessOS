# M29-3 — the-soak-sustained-concurrent-append-compact-read-with-the-chain-intact

## Context
Read `PROGRESS.md`, `src/ledger.py`, `prompts/m29/README.md`.

## Scope
Implement the M29-3 feature described in `prompts/m29/README.md`: a soak
harness — thousands of appends across concurrent writers while readers
and a compaction cycle run continuously; at the end every chain segment
verifies, no append was lost, and per-append latency stays bounded.
Seeded and deterministic where possible.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
