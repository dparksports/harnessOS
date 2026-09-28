# M10-5 — Documentation: ADRs and the transferable tutorial

## Context
Read `PROGRESS.md`, `prompts/m10/README.md`. Ten milestones produced a stack
of decisions that live in conversation history and close-out notes. This
prompt makes the reasoning transferable.

## Scope
1. **`docs/adr/`** — Architecture Decision Records, one per major decision
   (ADR-0001 the ledger protocol; 0002 capabilities over ambient authority;
   0003 at-least-once resume; 0004 content-addressed artifacts; 0005 the
   believe pipe's two-pipe model; 0006 project namespaces; 0007 the fast
   path's measured optimization; 0008 the deferred frontier opened in M10).
   Each: context, decision, consequences, alternatives rejected.
2. **`docs/TUTORIAL.md`** — the 30-minute walkthrough: install, run the
   suite, watch three-beats, write a workflow manifest, serve it, distill a
   skill, fork a run. Copied from the demo beats with commentary.
3. **README**: link ADRs + tutorial; prune anything superseded.

## Contract
Documentation matches the code exactly — every command copied from the docs
must work.

## Acceptance
```
bash scripts/test.sh
for cmd in $(grep -E '^\s+\$ ' docs/TUTORIAL.md | sed 's/\$ //'); do
  echo "$cmd"; done   # eyeball pass; every $ command exists in the repo
```
(Manual verification documented in the prompt's completion notes.)

## Guardrails
No code changes except import-path fixes the docs reveal. Update
`PROGRESS.md`.
