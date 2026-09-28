# M9-0 — Believe-pipe completeness

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` items #1, #2, #8, and
`prompts/m9/README.md`.

## Scope
1. **#1 — waiting propagation**: the ask-approved branch of
   `_process_intent` must propagate a waiting marker returned by
   `_maybe_claim` (a human-approved intent's fetch can itself need claim
   approval). Regression test: an ask-approved fetch under `ask_on.claims`
   parks the run; a second approval resumes it to `finished`.
2. **#2 — spawn lineage on approved asks**: the ask-approved branch journals
   `run.spawned` exactly like the normal path. Regression test: an
   ask-approved spawn produces the child + lineage record.
3. **#8 — document or cover stdout**: EITHER route `run_command` stdout
   bodies through the claim pipeline (source_kind `process`), OR write the
   exclusion into SPEC v9 ("process output is authored by the run's own
   effectors, not an external observation") with rationale. Pick one,
   implement/document, test the chosen behavior.

## Contract
No new authority. The monitor stays pure. All eight demos stay green.

## Acceptance
```
bash scripts/test.sh   # green, including the three new regression tests
```

## Guardrails
Smallest change that closes the finding. Update `PROGRESS.md` and
`docs/AUDIT.md` (mark closed with evidence).
