# M3-6 — The full-lifecycle demo and Milestone 3 close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v3), `prompts/m3/README.md`. Every piece
exists. This demo is the exit criterion: **the whole model lifecycle, governed
end to end** — design, train, kill-resume, verify, fine-tune, route — with all
prior demos still green.

## Scope
1. **`demo/model_lifecycle.py`** (beats, in the established style):
   - **BEAT 1 — design, statically rejected**: an over-budget ArchitectureSpec
     is denied at `train.start` admission by the monitor (dry-run compiler)
     — no training run exists afterward.
   - **BEAT 2 — train, kill, resume, verify**: base A trains on y=2x+1; the
     demo SIGKILLs the train run mid-training (child process), restarts it,
     the resumed run completes and its model artifact is byte-identical to an
     uninterrupted reference run; `eval.run` against the base suite passes →
     gate flips to `verified`.
   - **BEAT 3 — incremental, with the regression gate**: fine-tune base A on
     shifted data (y=3x+2) → adapter published under a suite that includes the
     base-dataset regression check; adapter verified; parent artifact bytes
     unchanged.
   - **BEAT 4 — compose**: base B trained on y=−x+5 (verified); a router sends
     small x to base A's adapter lineage and large x to base B — receipts name
     the serving model.
   - Tail: `cli.py replay` + `profile` output for the train run; assert every
     effect traced to a capability grant and the registry chain verifies.
2. **README.md**: Milestone 3 section (registry, dry-run compiler, TrainJob
   resume, the gate and quarantine, adapters, routing; demo quickstart).
3. **PROGRESS.md**: M3 close-out, mirroring M1's format.

## Contract
M0/v0.2/M1 semantics untouched; all three prior demos pass with zero edits.

## Acceptance
```
bash scripts/test.sh                                  # full suite green
python3 demo/three_beats.py                           # M0: PASS, unmodified
.venv/bin/python demo/research_lite.py                # v0.2: exits 0
.venv/bin/python demo/team_demo.py                    # M1: exits 0
.venv/bin/python demo/model_lifecycle.py              # M3 demo: exits 0
.venv/bin/python src/cli.py replay runs/registry.journal.jsonl
```

## Guardrails
Flake-proof: fixed ports, seeded training, generous timing bounds, real SIGKILL
only. Every capability demonstrated must have been granted — and every denied
action must be on the record. Update `PROGRESS.md` with the M3 close-out —
this prompt ends the chain.
