# M27-4 — the-story-demo-and-the-one-page-trust-receipt-handout

## Context
Read `PROGRESS.md`, `prompts/m27/README.md`, `demo/`.

## Scope
Implement the M27-4 feature described in `prompts/m27/README.md`:
`demo/story_demo.py` — the five-moment story (hired, locked door, ask
the manager, unplug it, report card) narrated entirely in
plain-language sentences drawn from real journal records it just
created, ending by printing the trust receipt; plus a `--handout` mode
that writes the one-page receipt (markdown) for leaving on a table.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
