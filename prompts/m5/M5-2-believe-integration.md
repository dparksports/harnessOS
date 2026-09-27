# M5-2 — Believe-pipe integration: [FACTS] vs [QUARANTINE]

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m5/README.md`. Claims and verdicts are
journaled; the context builder still treats all results as equal. This prompt
splits the world: **verified claims become facts and enter context; anything
else is visibly quarantined.**

## Scope
1. **`src/context.py`**: results section splits into two markers —
   `[FACTS]` (receipts whose claim verdict is `verified`, plus run-authored
   writes, which need no verification) and `[QUARANTINE]` (one line per
   unverified claim: `claim=<id> from=<source> — awaiting verification,
   content withheld`). Profiler `MARKERS` gains `[FACTS]` and `[QUARANTINE]`
   (`[RESULTS]` remains for run-authored receipts).
2. **Agent loop**: after each admitted `fetch_url`/external read, the verdict
   from the claim record determines which section the result lands in.
   Quarantined content is **withheld from context** — the agent sees that a
   claim exists, its source, and its status, never the bytes.
3. **Monitor synergy**: an agent proposing an intent whose *argument strings*
   quote quarantined claim content is not blocked (beliefs are free) — but the
   demo (M5-6) shows the auditor tracing any effect back to whether its
   justification was a fact or a quarantined claim.

## Contract
The context builder never includes quarantined bytes. Facts and claims are
both journaled — the asymmetry is only in what the model sees.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a `verify`-policy fetch with passing chain → content in
`[FACTS]`; (2) the same fetch under `quarantine` policy → `[QUARANTINE]` line
present, content bytes absent from the entire `model.turn` context; (3) after
a human approves (M5-3 stub: direct journal verdict), the claim's content
appears in `[FACTS]` on the next turn; (4) profiler attributes both new
categories.

## Guardrails
Quarantine hides bytes from the *model*, not from the audit — the journal
keeps everything. Update `PROGRESS.md`.
