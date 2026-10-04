# harnessOS Milestone 33 — Prompt Chain (the listening OS)

Six work orders (M33-0 … M33-5). Thesis: **the OS listens properly —
one port serving many workflows, a versioned API, rate limits per
token, signed webhooks, and TLS when asked.**

M32 gave agent authors the SDK; M33 matures the network edge that M17
sketched: from one-workflow-per-process localhost plumbing to a real
listening surface with the same governance discipline as everything
else.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M33-0 | Multi-workflow serving: one server routes `/run/<workflow>` | — |
| M33-1 | API versioning and per-token rate limits | M33-0 |
| M33-2 | TLS: `serve --tls cert key` wraps the listener | M33-0 |
| M33-3 | Signed webhooks: HMAC signatures with replay protection | M33-0 |
| M33-4 | The listening demo | M33-1–3 |
| M33-5 | Close-out: docs, release v3.3.0, all demos green | all |
