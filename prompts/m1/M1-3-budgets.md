# M1-3 — Budgets as a kernel resource

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m1/README.md`. Runs are concurrent and
can fan out — nothing bounds what they consume. This prompt makes token spend
a metered, enforced resource, exactly like the cgroup analogy: a run that
exhausts its budget is descheduled, not warned.

## Scope
1. **SPEC.md v2 addition**:
   - Budget spec (separate from capabilities): `{max_turns: 20, max_total_tokens?}`.
   - `model.turn` payload gains additive field `usage: {input_tokens,
     output_tokens}`.
   - Canned estimation rule (deterministic): tokens = `ceil(chars / 4)` per
     message part; `OpenAICompatModel` reads the API response's `usage` object
     when present, else estimates.
2. **Agent loop enforcement**: cumulative `input + output` tokens tracked from
   the run's own journal; **before each model turn**, if the projected total
   would exceed `max_total_tokens` → append `run.finished` with answer
   `budget exhausted` and stop. (`max_turns` enforcement from V3 unchanged.)
3. **Scheduler accounting**: on completion, `RunManager` sums the run journal's
   usage and records totals in `sched.completed` (`tokens_in`, `tokens_out`).
   Budget spec lives on `RunSpec`; unlimited remains the default (M0 behavior
   unchanged).

## Contract
Enforcement lives in the agent loop and scheduler — never in the model.
Estimation is a pure function of journaled content, so canned determinism
survives byte-identically.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a canned run whose budget cuts it off mid-script finishes with
`budget exhausted` at exactly the turn that crosses the limit, and no further
`model.turn` records exist; (2) the same script with a generous budget
completes normally; (3) every `model.turn` carries `usage`, and
`sched.completed` totals equal the per-turn sum; (4) M0 three-beats and the
v0.2 determinism test still pass (unlimited default = unchanged behavior).

## Guardrails
No new dependencies. Usage data is journaled *before* the next turn consults
it — the journal is the source of truth, not memory. Update `PROGRESS.md`.
