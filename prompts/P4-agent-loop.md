# P4 — The agent loop with a canned model

## Context
Read `PROGRESS.md` and `SPEC.md`. Available: protocol, ledger, monitor, effector.
Build against them; do not modify them.

## Scope
Implement three files:

1. `src/model.py` — the model seam:
   - `class CannedModel(steps)` — returns `steps[index]` for turn `index`
     (steps are dicts: `{"kind": "intent", "intent": {...}}` or
     `{"kind": "final", "answer": str}`); beyond the script it returns a final
     "script exhausted" answer. One-line comment noting a real model replaces
     this class behind the same interface.
2. `src/agent.py` — `run_agent(journal_path, goal, capabilities, model, workspace)`
   implementing the loop **and resume**:
   - Replay the journal for the run: count `model.turn` records (→ next turn
     index), detect a dangling `intent.proposed` with no admission outcome and
     reprocess it (decide → journal → execute if admitted) before continuing.
   - Fresh run: append `run.started`. Interrupted run: append `run.resumed`
     with `from_seq`.
   - Loop: call model → append `model.turn` → if intent: append
     `intent.proposed` → `monitor.decide` → append `intent.admitted`/`denied`
     → if admitted: `effector.execute` → append `effect.executed`; if final:
     append `run.finished` and return.
3. `src/run.py` — entry point: `python3 src/run.py --scenario demo`.
   Demo scenario: goal string; capabilities `{"allow_commands": ["echo", "ls",
   "cat"]}`; canned steps: (1) `write_file hello.txt`, (2) `run_command curl`
   (must be denied), (3) `run_command ["echo", "denial noted; continuing"]`,
   (4) final answer. **Logical clock** (base epoch + seq*1000 ms per SPEC.md) and
   fixed run ID so runs are deterministic. Paths: `runs/<run_id>/journal.jsonl`,
   workspace `runs/<run_id>/workspace`.

Tests in `test/test_agent.py`:
1. Full run on a fresh dir → journal contains `run.finished`; the denial for
   step 2 is present; no effect exists for the denied intent.
2. **Determinism**: run the scenario twice into two directories → the two
   journal files are byte-identical.

## Contract
Frozen: everything from P0–P3. The agent loop never executes an effect without
journaling the admission first, and never touches the filesystem except through
the effector.

## Acceptance
```
python3 -m unittest discover -s test -v   # all pass, including test_agent
```

## Guardrails
Stdlib only. The canned model is not a mock framework — it is the model seam.
No API calls in this milestone. Update `PROGRESS.md`.
