# harnessOS Milestone 52 — Prompt Chain (the readiness probe)

**liveness and readiness split — /health says the process is up, /ready says the OS is fit to serve, and an unhealthy OS says so with its findings.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M52-0 | the readiness gate | `GET /v1/ready` runs the doctor and returns 503 with findings when unfit, 200 with evidence when fit; /health stays cheap and cheap-only. |
| M52-1 | tests and close-out | both probes proven healthy and unhealthy; release **v2026.10.5.13** tagged. |
