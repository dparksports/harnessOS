# harnessOS Milestone 18 — Prompt Chain (the extensible OS)

Seven work orders (M18-0 … M18-6). Thesis: **the OS becomes extensible —
developers can add new intent kinds, verifiers, and effectors without
touching the kernel, through a well-defined plugin architecture.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M18-0 | Plugin protocol: register custom intent kinds, verifiers, effectors | — |
| M18-1 | Plugin lifecycle: load, enable, disable, uninstall | M18-0 |
| M18-2 | Plugin validation: schema-checked, sandboxed, capability-scoped | M18-0 |
| M18-3 | Plugin registry: publish, discover, install community plugins | M18-1 |
| M18-4 | Plugin composition: plugins that use other plugins' intents | M18-2 |
| M18-5 | Integration: the extensible system on camera | all |
| M18-6 | Close-out + the definitive release | all |
