# harnessOS Milestone 22 — Prompt Chain (the living models)

Seven work orders (M22-0 … M22-6). Thesis: **the OS drives real models,
not just canned ones — every fixture-only path is exercised live or
explicitly gated with a documented simulated mode.**

M21 retired known debt. M22 retires the other kind: subsystems that were
built but only ever proven against fixtures — the OpenAI-compatible model
client, LLM verifiers, the NumPy trainer, model merging. After M22, no
path in the OS is fake by default.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M22-0 | Provider hardening: timeouts, retries, error taxonomy, cost journaling | — |
| M22-1 | Live LLM verifier integration (env-gated, fixture fallback) | M22-0 |
| M22-2 | NumPy trainer convergence harness vs ToyTrainer | M22-0 |
| M22-3 | Model merging verified: merged artifacts pass gates | M22-2 |
| M22-4 | Secrets discipline: env-based credentials, journal redaction | M22-0 |
| M22-5 | The live demo: real-model run when configured, simulated otherwise | M22-1–4 |
| M22-6 | Close-out: fixture-only register empty, release v2.2.0 | all |
