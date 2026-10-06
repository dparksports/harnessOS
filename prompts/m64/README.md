# harnessOS Milestone 64 — Prompt Chain (the model retirement)

**a retired model is denied for inference even though its gate stays verified — retirement outranks verification.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M64-0 | retirement | registry.register('retirement', name) journals the retirement; the monitor denies model.infer for retired names. |
| M64-1 | tests and close-out | release **v2026.10.5.25** tagged. |
