# M1-5 — The team demo and Milestone 1 close-out

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m1/README.md`. All M1 machinery
exists. This prompt is the exit criterion: one demo that proves a governed
multi-run system — fan-out, narrowing, enforcement, attribution — with M0's
demo still passing untouched.

## Scope
1. **`demo/team_demo.py`**:
   - Workspace seeded with three note files.
   - A parent run (canned, `allow_spawn: true`, generous budget) whose script
     spawns **three children** — one per note — each narrowed to a single
     `read_file`-capable subset, each writing `summary-<i>.md`.
   - One child deliberately receives a tiny `max_total_tokens` budget and
     **must** end `budget_exhausted` (proves enforcement under fan-out).
   - `RunManager.drain()`, then assertions: all three child journals reached
     `run.finished` or the budget outcome; no child capability exceeds the
     parent's (verified from the system journal); parent finished; system chain
     verifies. Beat-by-beat printout in the established style; exit 0.
2. **Profiler in the demo**: print `profile` reports for the parent and each
   child — the demo's last lines show where tokens went.
3. **README.md**: Milestone 1 section (system ledger, scheduler, spawn,
   budgets, profiler; team demo quickstart).
4. **PROGRESS.md**: M1 close-out, mirroring M0's format.

## Contract
M0 and v0.2 semantics untouched; both prior demos pass with zero edits.

## Acceptance
```
bash scripts/test.sh                                  # full suite green
python3 demo/three_beats.py                           # M0 demo: PASS, unmodified
.venv/bin/python demo/research_lite.py                # v0.2 demo: exits 0
.venv/bin/python demo/team_demo.py                    # M1 demo: exits 0
.venv/bin/python src/cli.py replay runs/system.journal.jsonl
.venv/bin/python src/cli.py profile  runs/team-parent/journal.jsonl
```

## Guardrails
Flake-proof: order-insensitive system-journal assertions, fixed ports, generous
timing bounds. Every feature demonstrated must have been enabled by a
capability grant — that is the point of the demo. Update `PROGRESS.md` with
the M1 close-out — this prompt ends the chain.
