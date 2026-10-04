# M36-0 — merkle-roots-over-journal-segments

## Context
Read `PROGRESS.md`, `src/ledger.py`, `prompts/m36/README.md`.

## Scope
Implement the M36-0 feature described in `prompts/m36/README.md`:
`merkle.py` — leaves are record hashes grouped in fixed-size blocks
(1024); a per-block Merkle root is computed; the root manifest lists
(block, root, record_count) for the journal. Pure and deterministic.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
