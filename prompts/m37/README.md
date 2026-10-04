# harnessOS Milestone 37 — Prompt Chain (the recovery drill)

Six work orders (M37-0 … M37-5). Thesis: **not just runs recover — the
OS recovers: kill every long-running component at its worst moment and
prove the system comes back whole, with the drill as a repeatable
command.**

The chaos matrix proved per-run resume. M37 drills the SYSTEM: the
watch loop killed mid-fire, the server killed mid-request, the peer
killed mid-dispatch, a compact mid-write — each replays its
half-finished work from the ledger on restart.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M37-0 | The drill harness: scripted component kills with journal-state assertions | — |
| M37-1 | Watch-loop crash drills: killed mid-schedule and mid-trigger | M37-0 |
| M37-2 | Server crash drills: killed mid-run; the caller sees the truth | M37-0 |
| M37-3 | Peer crash drills: killed mid-dispatch; the job survives the queue | M37-0 |
| M37-4 | The recovery drill demo: every kill, every restart, one verdict | M37-1–3 |
| M37-5 | Close-out: docs, release v3.7.0, all demos green | all |
