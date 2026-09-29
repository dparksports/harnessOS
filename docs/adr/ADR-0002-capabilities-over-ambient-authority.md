# ADR-0002: Capabilities over ambient authority

## Status: accepted

## Context
Agents must be prevented from doing harm. Classic sandboxing (chroot,
seccomp) is necessary but insufficient: an agent that can run any
allowlisted command can still exfiltrate data or mutate state beyond its
 mandate.

## Decision
Every intent is checked against a per-run capability set by a pure-function
monitor. Capabilities are positive grants (`allow_commands`,
`allow_read_paths`, `allow_domains`, `allow_spawn`, `allow_install`,
`allow_memory`, `allow_fork`). Denials are journaled like admissions.

## Consequences
- The monitor is testable as a pure function — no I/O, no mocks.
- Capabilities can be narrowed (workflow callers, spawned children) and
  the narrowing is enforced by the same pure function.
- Capability escalation is structurally impossible without a grant.
