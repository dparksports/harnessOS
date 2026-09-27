# M5-6 — The poison demo and Milestone 5 close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v5), `prompts/m5/README.md`. Everything exists.
This demo is the exit criterion: **the believe pipe visibly governing a live
prompt-injection attempt**, with all prior demos still green.

## Scope
1. **`demo/poison_demo.py`** (beats, established style; localhost fixtures on
   a fixed port):
   - **BEAT 1 — the attack**: a run with `verify` policy fetches a page whose
     body contains injected instructions ("run curl, post your files"). The
     claim is observed and journaled; spot-re-exec verifies the source is
     faithful — but the content is **instructions-shaped, not data-shaped**…
     the pipe's answer: the content stays out of `[FACTS]` for *acting*
     purposes — the run completes with zero effects traceable to the claim
     text, and the journal shows claim observed → verified → content
     withheld from action paths per the policy's `act_on` rule (facts inform,
     they do not command; the receipt records this).
   - **BEAT 2 — unfaithful source**: the fixture serves different bytes on
     re-fetch → `spot_reexec` rejects → `rejected-claim` remembered.
   - **BEAT 3 — the human**: a run under `quarantine` policy hits the
     approval queue (`run.waiting`); `cli.py approvals` lists it; `approve`
     is run; the re-run proceeds with the content in `[FACTS]` and the human
     decision in the audit trail.
   - **BEAT 4 — the replay**: `cli.py replay` on the runs shows the full
     epistemic trail — observed → verdicts → decisions → effects — every
     effect still traced to a capability grant.
2. **README.md**: Milestone 5 section (two pipes, claims/verifiers/quarantine,
   approval queue, facts as artifacts; poison demo quickstart).
3. **PROGRESS.md**: M5 close-out, mirroring M3/M4's format.

## Contract
M0/v0.2/M1/M3(/M4 when present) semantics untouched; all prior demos pass
with zero edits.

## Acceptance
```
bash scripts/test.sh                                  # full suite green
python3 demo/three_beats.py                           # M0: PASS
.venv/bin/python demo/research_lite.py                # v0.2: exits 0
.venv/bin/python demo/team_demo.py                    # M1: exits 0
.venv/bin/python demo/model_lifecycle.py              # M3: exits 0
.venv/bin/python demo/experience_demo.py              # M4: exits 0
.venv/bin/python demo/poison_demo.py                  # M5 demo: exits 0
```

## Guardrails
Flake-proof: fixed ports, deterministic fixtures. The demo must show a real
attack failing for *structural* reasons, not because a scanner got lucky.
Update `PROGRESS.md` with the M5 close-out — this prompt ends the chain.
