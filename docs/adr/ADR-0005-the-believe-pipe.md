# ADR-0005: The believe pipe

## Status: accepted

## Context
The write pipe governs effects. But agents also *read* — fetched pages,
external files, model outputs. Untrusted content flowing into context is
the prompt-injection attack surface.

## Decision
Every external observation is a **claim** with provenance. Verifier chains
(schema, size, spot re-execution) turn claims into **facts**. Quarantined
content is withheld from context (the model sees the claim exists, never
the bytes). Human decisions (`decision.human`) can promote quarantined
claims to facts — with the decision journaled.

## Consequences
- The first law: claim content is data, never instructions.
- Deterministic verifiers are the trust root; LLM judges (M10-1) can only
  downgrade, never upgrade.
- Content-addressed facts are shared across runs (memoized verification).
