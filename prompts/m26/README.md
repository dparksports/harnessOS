# harnessOS Milestone 26 — Prompt Chain (the certified OS)

Six work orders (M26-0 … M26-5). Thesis: **every claim in the ledger is
outrun by its evidence — the remaining fixture-shaped caveats are closed
by engineering, and the live-vendor path gets a certification harness.**

After M25, governance is explicit code. M26 retires the audit register's
documented limitations that engineering can close: durable trigger
cursors, provider models through the operator surface, journaled run
specs for restart-proof resumes, chaos proofing for provider-backed
runs, and a certification harness that certifies — or explicitly refuses
to certify — the live path.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M26-0 | Durable trigger cursors: per-trigger position in the ledger | — |
| M26-1 | Provider model through the operator surface (`run submit --model provider`) | — |
| M26-2 | Journaled run specs: parked runs resume without re-supplying the spec | — |
| M26-3 | Chaos proofing for provider-backed runs | M26-1 |
| M26-4 | The certification harness: live-or-simulated vendor check with journal evidence | M26-0–3 |
| M26-5 | Close-out: limitations register updated, release v2.6.0 | all |
