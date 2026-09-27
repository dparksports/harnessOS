# M5-3 — The approval queue: allow / deny / ask

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m5/README.md`. The monitor is
two-valued (admit/deny). This prompt adds the third value — **ask** — and the
human queue that answers it. Human attention was always the scarcest resource
the scheduler manages; it finally gets a first-class interface.

## Scope
1. **SPEC v5 addition** — policy escalation: capabilities gain
   `ask_on: {"claims": bool, "intents": [intent kinds]}`. When the monitor's
   decision would be `deny` **solely because of quarantine** (a claim-derived
   intent) or the kind is listed in `ask_on`, the decision becomes
   `{decision: "ask", reason}` — journaled as `intent.asked`.
2. **The queue**: pending asks are written to `runs/approvals/` as one JSON
   file per ask (`<run_id>.<intent_id>.ask.json`: run, intent, reason, claim
   ids). The run appends `run.waiting {on: ask_id}` and suspends (outcome
   `waiting` in `sched.completed`).
3. **CLI**: `src/cli.py approvals` — lists pending asks; `approve <ask_file>`
   / `reject <ask_file>` — writes the decision into the ask file and journals
   `decision.human {ask_id, approved: bool}` in the system journal.
4. **Resume**: re-running a waiting run replays, finds the decided ask, and
   proceeds (approved → the original intent is admitted; rejected → denied
   with reason `rejected by human`). Undecided → still waiting.

## Contract
`ask` is a monitor verdict, decided by policy — never by the agent. A human
decision is journaled like every other event; no decision is ever made in
memory only.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a run whose policy asks on quarantined-claim use suspends with
outcome `waiting` and a pending ask file; (2) `approve` + re-run → the intent
executes, decision journaled; (3) `reject` + re-run → denied
`rejected by human`; (4) `approvals` CLI lists and clears the queue;
(5) runs without `ask_on` behave exactly as before (deny stays deny).

## Guardrails
The queue is files on disk — inspectable, greppable, no daemon. Update
`PROGRESS.md`.
