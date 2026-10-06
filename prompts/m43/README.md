# harnessOS Milestone 43 — Prompt Chain (the workspace diff)

Five work orders (M43-0 … M43-4). Thesis: **a run's workspace is part of
its story — file manifests with content hashes make every side effect
comparable, and any two runs can be diffed.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M43-0 | The workspace manifest: path + sha256 for every file, derived on demand | — |
| M43-1 | The diff: added/removed/changed between two run workspaces | M43-0 |
| M43-2 | The CLI: `harness ws <run>` and `harness ws-diff <a> <b>` | M43-1 |
| M43-3 | The demo | M43-2 |
| M43-4 | Close-out: release v2026.10.5.4, all demos green | all |
