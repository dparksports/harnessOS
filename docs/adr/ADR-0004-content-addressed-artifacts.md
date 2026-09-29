# ADR-0004: Content-addressed artifacts

## Status: accepted

## Context
Models, datasets, skills, and workflows must be immutable, traceable, and
shareable across runs and projects.

## Decision
Artifact ids are `sha256:` of canonicalize({kind, content}). Publishing is
journaled and deduplicated. Names are the access identity; ids are the
integrity guarantee. Lineage (parents, created_by) links artifacts into a
DAG.

## Consequences
- Immutability is free (mutation changes the id).
- Upgrades append; rollback is trivial.
- Two names can alias the same content (the same model under two names is
  the same artifact).
- The registry's `all()` returns one entry per *name*, not per id.
