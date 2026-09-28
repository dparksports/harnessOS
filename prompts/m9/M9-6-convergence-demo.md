# M9-6 — The convergence demo and close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v9), `prompts/m9/README.md`, and
`docs/AUDIT.md`. Everything exists. This demo closes the audit: **every
finding exercised on camera, every fix evidenced**, with all eight prior
demos still green.

## Scope
1. **`demo/convergence_demo.py`** (beats, established style):
   - **BEAT 1 — believe completeness**: an ask-approved fetch under
     `ask_on.claims` parks, resumes on the second approval, and journals
     `run.spawned` for an approved spawn.
   - **BEAT 2 — memory coverage**: a namespace with a train record, a
     workflow, and a claim → `search` finds all three.
   - **BEAT 3 — gate facts**: an eval publishes a gate fact;
     `gate_status` and the fact ledger agree.
   - **BEAT 4 — tiering + grants**: a tiered real-shape model dispatches
     per policy (fixture endpoints); a workflow step beyond the caller's
     grants is denied.
   - **BEAT 5 — registry scale**: the concurrent register/read stress test
     passes with exact counts.
   - **BEAT 6 — signing**: a signed package installs; a tampered one is
     rejected.
   - **Tail**: `cli.py doctor` all PASS; `docs/AUDIT.md` updated — every
     finding marked closed with the evidence pointer.
2. **Docs sweep**: README, SPEC (v9 additions), PROGRESS — updated so that
   **no statement contradicts the code**.
3. **PROGRESS.md**: M9 close-out, mirroring M8's format.

## Contract
M0 through M8 semantics untouched; all eight prior demos pass with zero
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
.venv/bin/python demo/resilience_demo.py              # M8: exits 0
.venv/bin/python demo/convergence_demo.py             # M9 demo: exits 0
```

## Guardrails
The convergence demo may import from any prior demo's helpers but must not
modify them. Update `PROGRESS.md` with the M9 close-out — this prompt ends
the chain.
