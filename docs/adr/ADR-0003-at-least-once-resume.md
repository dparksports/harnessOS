# ADR-0003: At-least-once resume semantics

## Status: accepted

## Context
A crash between journaling an admission and executing the effect leaves the
work in a dangling state. The system must recover.

## Decision
On resume, the agent replays the journal and re-executes dangling work:
unprocessed model turns re-emit their intents, dangling proposed intents
are decided and journaled, admitted-but-unexecuted intents are re-executed.
Effects are at-least-once — effectors must be safe to re-run.

## Consequences
- Exactly-once would require transactional effectors, which is a
  deployment concern, not a protocol concern.
- The chaos matrix (M8-2) proves equivalence at every seq position.
