# harnessOS Milestone 17 — Prompt Chain (the connected system)

Seven work orders (M17-0 … M17-6). Thesis: **the OS becomes a network
service — authenticated API endpoints, webhook notifications, a client
library, and the integration surface that external systems can build on.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M17-0 | API surface: RESTful endpoints for every CLI command | — |
| M17-1 | Webhook notifications: journal events pushed to subscribers | M17-0 |
| M17-2 | Client library: a Python SDK wrapping the API | M17-0 |
| M17-3 | Capability delegation: agents grant scoped sub-capabilities to each other | M17-0 |
| M17-4 | Policy composition: per-project policy profiles | M17-0 |
| M17-5 | Integration: the full API surface under stress | all |
| M17-6 | Connected demo + close-out | all |
