# harnessOS Milestone 49 — Prompt Chain (the artifact search)

**`harness search <query>` — find artifacts by name, kind, and content substring across the registry.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M49-0 | registry search | `registry.search(q, kind=None)` — name/kind/content-substring matching, deterministic order. |
| M49-1 | the CLI | `harness search <q> [--kind k]` with `--json`. |
| M49-2 | tests and close-out | release **v2026.10.5.10** tagged. |
