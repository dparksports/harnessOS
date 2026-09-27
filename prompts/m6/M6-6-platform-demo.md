# M6-6 — The platform demo and Milestone 6 close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v6), `prompts/m6/README.md`. Everything exists.
This demo is the exit criterion: **the platform story end to end** — package a
skill, install it, serve a workflow over HTTP, drive it from an external
client, isolate two projects — with all prior demos still green.

## Scope
1. **`demo/platform_demo.py`** (beats, established style):
   - **BEAT 1 — package**: build a skill package for the greeting skill,
     install it into a fresh project `platform` (checksum verified).
   - **BEAT 2 — serve**: register a two-write workflow manifest in the
     project, serve it on a fixed port, and drive it from an external client
     (a plain `urllib` POST — the client shares no code with the server).
     Assert the run id, the outputs, and the journal chain.
   - **BEAT 3 — boundary**: a client request whose params would use an
     ungranted command → the run records the denial; the endpoint returns
     the run id anyway (the boundary is visible in the audit, not hidden).
   - **BEAT 4 — isolation**: a second project cannot see the first
     project's skill; export → install bridges it, journaled on both sides.
   - Tail: `ps` over the project, `facts`/`replay` spot checks, all chains
     verified.
2. **README.md**: Milestone 6 section (manifests, engine, packages,
   endpoints, console, projects; platform demo quickstart).
3. **PROGRESS.md**: M6 close-out, mirroring M5's format.

## Contract
M0 through M5 semantics untouched; all six prior demos pass with zero edits.

## Acceptance
```
bash scripts/test.sh                                  # full suite green
python3 demo/three_beats.py                           # M0: PASS
.venv/bin/python demo/research_lite.py                # v0.2: exits 0
.venv/bin/python demo/team_demo.py                    # M1: exits 0
.venv/bin/python demo/model_lifecycle.py              # M3: exits 0
.venv/bin/python demo/experience_demo.py              # M4: exits 0
.venv/bin/python demo/poison_demo.py                  # M5: exits 0
.venv/bin/python demo/platform_demo.py                # M6 demo: exits 0
```

## Guardrails
Flake-proof: fixed ports, order-insensitive concurrency assertions. The
platform adds *convenience over the same kernel* — any feature that would
require new monitor or ledger semantics belongs in a later milestone.
Update `PROGRESS.md` with the M6 close-out — this prompt ends the chain.
