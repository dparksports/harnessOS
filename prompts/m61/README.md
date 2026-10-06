# harnessOS Milestone 61 — Prompt Chain (the workflow composition)

**workflows call workflows — a step of kind workflow executes a nested manifest as part of the parent run.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M61-0 | nested workflows | _build_steps expands kind=workflow steps into the nested manifest's steps with prefixed ids. |
| M61-1 | tests and close-out | release **v2026.10.5.22** tagged. |
