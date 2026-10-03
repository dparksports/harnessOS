# M27-0 — the-story-renderer-journal-to-plain-language-narrative-and-the-trust-receipt

## Context
Read `PROGRESS.md`, `src/ledger.py`, `src/agent.py`, `prompts/m27/README.md`.

## Scope
Implement the M27-0 feature described in `prompts/m27/README.md`: a pure
`story.py` with `render_story(records, run_id)` (a chronological
plain-language narrative: hired, thought, wanted to, allowed/denied and
why, did it, asked a human, resumed after a crash, finished) and
`render_receipt(records, run_id)` (the trust receipt: what was asked,
what was done, what was refused, what a human approved, tokens and cost,
the seal statement — verified chain, record count).

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
