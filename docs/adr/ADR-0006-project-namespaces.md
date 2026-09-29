# ADR-0006: Project namespaces

## Status: accepted

## Context
Multiple tenants sharing one `runs/` directory cannot be isolated.

## Decision
Projects are directories under `runs/projects/<name>/` containing their own
system ledger, registry, approvals, and run directories. Crossing projects
requires the export→install bridge, journaled on both sides.

## Consequences
- Isolation is directory-shaped and journal-honest.
- Memory recall is scoped to the project's run journals.
- Cross-project access is explicitly granted and audited.
