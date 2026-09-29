# harnessOS Milestone 11 — Prompt Chain (federation and the frontier)

Seven work orders (M11-0 … M11-6). Thesis: **the OS leaves the laptop —
authenticated endpoints, remote training dispatch, federated projects, and
production hardening.** This milestone closes the last deferred-frontier
items from the original design and the AUDIT register.

## Ladder position

- **M0 → M10** — protocol through 1.0 graduation (M10 executed or not; the
  M11 chain assumes M10-0 packaging is done but tolerates its absence).
- **M11 (this chain)** — the items that were deferred because they need
  networking, authentication, or multi-process coordination:
  - Authenticated serving (tokens + TLS-ready)
  - Remote training dispatch (GPU worker protocol)
  - Cross-project federation (registry replication)
  - `assert_stable` wired into production (SPEC O8)
  - Eval data content hashes (SPEC O6)
  - Manifest budget coverage (SPEC O7)

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M11-0 | Auth tokens + TLS-ready endpoints + `assert_stable` wired | — |
| M11-1 | Remote training dispatch protocol + `content_sha256` on eval facts | M11-0 |
| M11-2 | Manifest budget coverage (dry-run train intents through the monitor) | M11-0 |
| M11-3 | Cross-project federation: registry replication protocol | M11-0 |
| M11-4 | Cross-instance registry locking + `file-external` freshness | M11-0 |
| M11-5 | Convergence: lint pass, unused import cleanup, demo polish | all |
| M11-6 | Federation demo + close-out | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v11**; envelope stays v1; all ten demos stay green.
- **Network features use localhost fixtures in tests** — no live network.
- **Auth tokens never enter journals.**
