# M4-5 — The learning curve: measured cost decay

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m4/README.md`. The distiller's promise
(efficiency Stage 5) is quantitative: **cost per task class decays over the
system's lifetime.** This prompt proves it with the profiler, not prose.

## Scope
1. **`src/learning.py`** — `cost_curve(reports: [{label, profile}]) -> dict`:
   given profiler reports for a manual run and a skill-based run of the same
   task shape, compute `{manual_turns, manual_tokens, skill_turns,
   skill_tokens, decay_ratio}` where `decay_ratio = skill_tokens /
   manual_tokens` (< 1 means cheaper). Pure function over profiler output.
2. **CLI**: `src/cli.py cost-curve <manual_journal> <skill_journal>` — prints
   both profiles' totals and the decay ratio. Exit 0 always (the ratio is
   data, not a pass/fail gate); the *tests* assert the ratio.
3. No new intents, no behavior change — this prompt is measurement, like
   M1-4 was.

## Contract
The manual baseline and the skill run must perform the **same task shape**
(same effects on the same paths) — the test constructs both from the same
distilled source pair so the comparison is honest.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) distill a two-write skill from two manual runs; run the task a
third time manually (canned, ~3 turns + model usage) and once via `skill.run`
(1 turn + zero-model inner steps) → `decay_ratio < 0.5`; (2) the skill run's
inner effects exist and are attributed to the invoking run; (3) `cost-curve`
CLI exits 0 on the two journals and prints the ratio; (4) reports for journals
without usage data degrade gracefully.

## Guardrails
No gaming: the skill run must accomplish the same effects (same paths, same
bytes written), verified in the test — a cheaper run that did less is not a
decay, it's a bug. Update `PROGRESS.md`.
