# harnessOS Milestone 32 — Prompt Chain (the authoring SDK)

Six work orders (M32-0 … M32-5). Thesis: **agents become first-class
artifacts — authored declaratively, tested against scenarios, versioned,
and deployed; nothing hand-wired reaches the ledger.**

M31 taught the fleet to learn. M32 gives the people who write agents the
same discipline the OS gives everything else: an agent is an artifact
with a declared goal shape, capabilities, and model binding; it proves
itself against scenarios before deployment; and schedules and triggers
reference deployed versions, never loose scripts.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M32-0 | Agent manifests: declarative agent artifacts in the registry | — |
| M32-1 | The scenario harness: agents prove themselves against scenarios before verification | M32-0 |
| M32-2 | Deployment and versions: deploy, diff, rollback; schedules reference deployed agents | M32-1 |
| M32-3 | The author CLI: `harness agents new/list/test/deploy/run` | M32-2 |
| M32-4 | The author demo: author → a scenario catches a bug → fix → deploy → schedule | M32-3 |
| M32-5 | Close-out: docs, release v3.2.0, all demos green | all |
