# M29-2 — boundary-hostility-injection-and-traversal-tricks-denied-or-safely-contained

## Context
Read `PROGRESS.md`, `src/monitor.py`, `src/effector.py`,
`prompts/m29/README.md`.

## Scope
Implement the M29-2 feature described in `prompts/m29/README.md`: a
boundary gauntlet for hostile intent payloads — shell metacharacters,
newlines and null bytes in argv, unicode look-alike traversal, absolute
and UNC-style paths, oversized fields — each either denied at admission
or executed safely inside the workspace, with the behavior asserted.
Nothing executes outside the workspace; nothing crashes the run.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
