# P5 — Kill-and-resume: the three-beat demo (the milestone)

## Context
Read `PROGRESS.md` and `SPEC.md`. Available: P0–P4, including `src/run.py`
(resume-capable) and the deterministic demo scenario. Build against them; do not
modify them.

## Scope
Implement `demo/three_beats.py` — a parent orchestrator that proves the thesis:

1. Wipe `runs/demo-run/`, then spawn the run as a **child process**
   (`python3 src/run.py --scenario demo`).
2. Poll the journal file until the first `effect.executed` whose receipt kind is
   `write_file` → print **BEAT 1 (admit + execute)**.
3. Poll until an `intent.denied` record appears → print **BEAT 2 (deny)**.
4. Send `SIGKILL` to the child, wait for exit; assert the journal has no
   `run.finished` → print **BEAT 3a (killed mid-run)**.
5. Respawn the child; wait for `run.finished` → print **BEAT 3b (resumed and
   completed)**.
6. Load the full journal, `verify_chain` → print chain OK and a one-line summary
   per record (seq, type, key detail). Exit 0.

Polling: read the JSONL file directly, parse complete lines, ignore a torn tail.
Every wait has a timeout (15s) — on timeout, print diagnostics and exit 1.

## Contract
Frozen: everything from P0–P4. The demo adds no OS code — it only orchestrates
and observes.

## Acceptance
```
python3 demo/three_beats.py   # exits 0, prints BEAT 1, BEAT 2, BEAT 3a, BEAT 3b, chain OK
```

## Guardrails
Stdlib only. The kill must be a real SIGKILL of a real child process — no
simulated crashes inside the run. If the demo is flaky, fix the demo, never the
resume semantics. Update `PROGRESS.md`.
