# harnessOS Milestone 31 — Prompt Chain (the learning fleet)

Six work orders (M31-0 … M31-5). Thesis: **what one node learns, every
node earns — but only after the evidence crosses the wire.**

M28 connected the machines; M30 shipped the OS. M31 closes the loop
across them: skills and verified facts discovered on any node carry
their provenance, are re-verified on arrival (never trusted), feed
peer reputation, and improve scheduling fleet-wide — all journaled.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M31-0 | Portable learning artifacts: distilled skills/facts carry their provenance | — |
| M31-1 | Re-verification on arrival: imports are proven locally before registration | M31-0 |
| M31-2 | Peer reputation: dispatch outcomes build per-node trust | M31-0 |
| M31-3 | The fleet loop: watch cycles distill locally and gossip fleet-wide | M31-1–2 |
| M31-4 | The learning-fleet demo | M31-3 |
| M31-5 | Close-out: docs, release v3.1.0, all demos green | all |
