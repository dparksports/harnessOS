# M8-5 — The resilience demo and the release close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v8), `prompts/m8/README.md`. Everything
exists. This demo is the exit criterion: **the OS surviving, on camera** —
the chaos matrix, compaction, backup/restore, migration, doctor — with all
seven prior demos still green. Then the release close-out.

## Scope
1. **`demo/resilience_demo.py`** (beats, established style):
   - **BEAT 1 — the chaos matrix**: run the matrix over a canonical
     multi-effect run; print per-position outcomes; assert zero diverged.
   - **BEAT 2 — chaos on training**: the matrix over a training run — every
     position produces the byte-identical model artifact.
   - **BEAT 3 — compaction**: compact the run's journal; the archive
     verifies; the compacted journal replays and audits.
   - **BEAT 4 — backup/restore drill**: backup the namespace, corrupt the
     backup (flip a byte), watch restore refuse, restore the pristine
     backup, verify all chains.
   - **BEAT 5 — migration**: migrate a pre-usage journal with the harness;
     idempotency shown; chain verified.
   - **Tail**: `cli.py doctor` — all PASS; `cli.py stats` — the totals.
2. **README.md**: Milestone 8 section (compaction, backup/restore, the
   chaos matrix, migrations, doctor/stats; resilience demo quickstart) and a
   final **Architecture** section: the whole system in ten lines (two pipes,
   one journal, capabilities, scheduler, models, memory, believe pipe,
   platform, fast path, operations).
3. **PROGRESS.md**: M8 close-out and the final ladder table.
4. **Release**: `git tag v0.8.0-m8 && git push origin v0.8.0-m8` after the
   commit+push.

## Contract
M0 through M7 semantics untouched; all seven prior demos pass with zero
edits.

## Acceptance
```
bash scripts/test.sh                                  # full suite green
python3 demo/three_beats.py                           # M0: PASS
.venv/bin/python demo/research_lite.py                # v0.2: exits 0
.venv/bin/python demo/team_demo.py                    # M1: exits 0
.venv/bin/python demo/model_lifecycle.py              # M3: exits 0
.venv/bin/python demo/experience_demo.py              # M4: exits 0
.venv/bin/python demo/poison_demo.py                  # M5: exits 0
.venv/bin/python demo/platform_demo.py                # M6: exits 0
.venv/bin/python demo/speed_demo.py                   # M7: exits 0
.venv/bin/python demo/resilience_demo.py              # M8 demo: exits 0
```

## Guardrails
The chaos matrix may be slow — keep the canonical run small (4 effects) and
the training run short. Update `PROGRESS.md` with the M8 close-out and the
release summary — this prompt ends the chain and the roadmap.
