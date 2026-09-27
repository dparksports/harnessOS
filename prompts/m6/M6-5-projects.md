# M6-5 — Projects: namespaces for tenants

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m6/README.md`. One flat `runs/`
directory cannot host multiple tenants. This prompt adds **projects** —
namespaces that scope runs, registries, approvals, and grants.

## Scope
1. **SPEC v6 addition** — a project is a directory `runs/projects/<name>/`
   containing its own `system.journal.jsonl`, `registry.journal.jsonl`,
   `approvals/`, and run directories. The root `runs/` remains the operator's
   default project.
2. **`RunManager(runs_dir, project=None)`** — when `project` is set, all
   paths (system journal, registry, run dirs, approvals) resolve under
   `runs/projects/<name>/`. `Registry`, `MemoryIndex`, and the approvals CLI
   grow the same optional project parameter.
3. **Isolation by default**: a project's registry is empty at creation —
   datasets/models/skills registered in another project are invisible unless
   explicitly re-registered (export → install is the sanctioned bridge, and
   it is journaled on both sides).
4. **`cli.py projects [runs_dir]`** — lists projects with run counts.
5. Memory: recall scoped to the project's run journals (the index rebuild
   walks the project's runs only).

## Contract
Isolation is directory-shaped and journal-honest: crossing projects requires
an explicit, journaled export/import. No hidden shared state.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) two projects each register a dataset with the same name but
different content → each `by_name` returns its own; (2) a run in project A
cannot resolve a model registered only in project B (registry lookup returns
None → quarantined/unknown); (3) export from A → install into B → B sees it,
and both journals carry the event; (4) memory recall in B does not surface
A's runs; (5) `projects` CLI lists both with run counts.

## Guardrails
No new storage formats — a project is the same primitives, rooted elsewhere.
Update `PROGRESS.md`.
