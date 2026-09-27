# M4-6 — The experience demo and Milestone 4 close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v4), `prompts/m4/README.md`. Every piece
exists. This demo is the exit criterion: **the OS visibly learns** — recall,
distillation, invocation, and time travel in one script — with all prior
demos still green.

## Scope
1. **`demo/experience_demo.py`** (beats, established style):
   - **BEAT 1 — two manual runs**: the same task shape twice (write a
     greeting file, echo a confirmation; different filenames), profiles
     printed (turns + tokens each).
   - **BEAT 2 — distill**: the distiller mines the pair into skill
     `greeting`, registered with lineage = both run ids.
   - **BEAT 3 — invoke**: a third run performs the task via `skill.run` with
     `{"p1": "greeting-3.txt"}` — inner effects journaled, file exists,
     profiler shows the decay (fewer turns, fewer tokens than BEAT 1).
   - **BEAT 4 — recall**: a fresh run with `allow_memory` gets a `[MEMORY]`
     section citing the earlier runs' effects.
   - **BEAT 5 — time travel**: take the budget-exhausted pattern from a small
     run, fork it before exhaustion with a larger budget → the fork completes;
     parent journal byte-identical; `run.forked` on the record.
   - Tail: registry + system chains verify; audit shows every effect traced to
     a grant.
2. **README.md**: Milestone 4 section (memory index, recall, distiller,
   skills, fork; the learning-curve result; demo quickstart).
3. **PROGRESS.md**: M4 close-out, mirroring M3's format.

## Contract
M0/v0.2/M1(/M2/M3 when present) semantics untouched; all prior demos pass with
zero edits.

## Acceptance
```
bash scripts/test.sh                                  # full suite green
python3 demo/three_beats.py                           # M0: PASS, unmodified
.venv/bin/python demo/research_lite.py                # v0.2: exits 0
.venv/bin/python demo/team_demo.py                    # M1: exits 0
.venv/bin/python demo/model_lifecycle.py              # M3: exits 0
.venv/bin/python demo/experience_demo.py              # M4 demo: exits 0
.venv/bin/python src/cli.py search "greeting"
```

## Guardrails
Flake-proof: seeded mining, deterministic scoring, generous timing bounds.
Every demonstrated capability was granted; every denial is on the record.
Update `PROGRESS.md` with the M4 close-out — this prompt ends the chain.
