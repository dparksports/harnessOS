# ADR-0008: The deferred frontier

## Status: accepted

## Context
Each milestone deferred items that needed networking, authentication, real
compute, or LLM integration. Those deferrals were justified at the time;
now the system is mature enough to open them.

## Decision
M10 opens the frontier: LLM-assisted verifiers (opt-in, downgrade-only),
cooperative preemption, a NumPy Trainer backend (proving the seam), model
merging behind the gate, and packaging. Each was a named deferral with a
rationale; each now has a test-first implementation path.

## Consequences
- LLM verifiers can quarantine but never verify (deterministic trust root).
- Preemption is cooperative (turn boundaries only).
- NumPy is the first non-stdlib dependency after requests.
