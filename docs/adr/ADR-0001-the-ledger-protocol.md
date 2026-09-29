# ADR-0001: The ledger protocol

## Status: accepted

## Context
Agents need durable, auditable, replayable state. Classic databases add
operational overhead (connections, schemas, migrations). File-based state
without structure is unauditable.

## Decision
Every piece of state lives in an append-only, hash-chained JSON Lines file.
The envelope is `{v, seq, ts, type, payload, prev, hash}` with
`hash = sha256(canonicalize(record minus hash))`. Appends are fsync'd.
Compaction archives verified prefixes as self-contained chain segments.

## Consequences
- Replay, resume, audit, and determinism all fall out of one decision.
- Multi-instance writes require `O_APPEND` + `reload()` before appending.
- Journals grow monotonically; compaction manages growth without loss.
- The format is language-neutral: the reference implementation is Python,
  but the wire format is just JSON Lines.
