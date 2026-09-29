# ADR-0007: Measured optimization (the fast path)

## Status: accepted

## Context
Optimization without measurement is guessing. The system needs to get
faster, but every optimization must show its number.

## Decision
Every optimization ships with a profiler-based test asserting the win.
Prefix discipline (context assembly is deterministic), turn memoization
(exact context hash key), model tiering (pure classification), and
idempotent read-only workflows are implemented. The benchmark harness
runs the same tasks naive vs optimized with a committed baseline and a
regression gate.

## Consequences
- An optimization without a measurement is reverted.
- The profiler (`prefix_share`, token attribution, cost curves) is the
  gatekeeper.
