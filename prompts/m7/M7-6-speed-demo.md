# M7-6 — The speed demo and Milestone 7 close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v7), `prompts/m7/README.md`. Everything
exists. This demo is the exit criterion: **the same task, four ways, with the
numbers on the wall** — naive, prefix-stable, memoized, tiered — plus a
quota rejection — with all prior demos still green.

## Scope
1. **`demo/speed_demo.py`** (beats, established style):
   - **BEAT 1 — naive**: the research-shaped task run with no optimization
     policies; profile printed.
   - **BEAT 2 — prefix-stable + memoized**: the same task with
     `cache_policy` enabled — the second execution of the identical context
     is served from the turn cache (usage zeros, `cached: true`); the
     profiler's prefix_share is printed.
   - **BEAT 3 — tiered**: the task under a model policy — routine steps
     dispatched to the small tier (assert via per-turn `tier` fields).
   - **BEAT 4 — quota**: a project over its token quota is refused at
     submission with `quota.exceeded` journaled.
   - Tail: the `bench` table; all chains verified; all prior demos green.
2. **README.md**: Milestone 7 section (prefix discipline, turn cache,
   tiering, idempotent workflows, quotas, benchmark; speed demo quickstart).
3. **PROGRESS.md**: M7 close-out, mirroring M6's format.

## Contract
M0 through M6 semantics untouched; all seven prior demos pass with zero
edits. Every beat's claim is a number from the profiler.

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
.venv/bin/python demo/speed_demo.py                   # M7 demo: exits 0
```

## Guardrails
Flake-proof: canned models everywhere, no network beyond localhost fixtures,
fixed ports. An optimization that cannot show its number in this demo gets
reverted. Update `PROGRESS.md` with the M7 close-out — this prompt ends the
chain.
