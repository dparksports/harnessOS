# M4-3 — Skill invocation: macros through the monitor, never around it

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m4/README.md`. Skills exist as
artifacts; nothing runs them. This prompt makes invocation a gated syscall —
**a skill is a macro, and every inner step still goes through propose →
decide → execute.**

## Scope
1. **SPEC v4 addition** — new intent: `skill.run {skill_name, params}`
   (`params`: `{p1: value, ...}` filling the template slots). Admitted iff:
   - `allow_skills` contains `skill_name`, and
   - the skill's `required_capabilities` form a **subset** of the invoker's
     (per-list, exactly like spawn narrowing — the same rule, reused).
2. **Effector**: resolve the skill artifact from the registry; validate all
   `params` slots are filled (missing → error receipt); expand the template
   (slot values are strings substituted into the step literals); execute the
   steps **inline through the normal pipeline** — each inner step is journaled
   as its own `intent.proposed → admitted/denied → effect.executed` with ids
   like `skill-<name>.<n>`; inner denials abort the skill (error receipt,
   nothing bypasses the monitor). The template's `final` step becomes the
   skill receipt's `answer`.
3. Skill runs make **no model calls** — that is the cost win M4-5 measures.
   Inner effects are attributed to the invoking run.

## Contract
The invoker's capabilities bound the skill — a skill can never do more than
its invoker could have done by hand. Required-capability subset check is pure
and lives in the monitor.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) invoking a distilled two-write skill with `{"p1": "x.txt"}`
produces both inner effects, journaled with skill-prefixed intent ids, and the
file exists; (2) a skill whose required capabilities include a command the
invoker lacks → denied `capability escalation denied` (narrowing reused);
(3) missing `params` slot → error receipt, no partial effects; (4) an inner
step the monitor denies (e.g. ungranted command) aborts the skill with the
denial journaled — no silent continuation.

## Guardrails
No model calls inside skill execution. No new dependencies. Update
`PROGRESS.md`.
