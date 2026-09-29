# harnessOS Milestone 12 — Prompt Chain (production readiness)

Seven work orders (M12-0 … M12-6). Thesis: **the OS is ready to deploy —
monitoring, metrics export, security review, performance benchmarks, and an
operational runbook.** This is the last milestone before the system is
handed to real users.

## Ladder position

- **M0 → M11** — all prior milestones complete.
- **M12 (this chain)** — production readiness. Nothing here adds new
  authority; everything here makes the existing system observable,
  measurable, and trustworthy in production.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M12-0 | Metrics export: Prometheus-format counters and gauges | — |
| M12-1 | Security review: token validation, path traversal audit, injection re-check | M12-0 |
| M12-2 | Performance benchmarks at scale: 1000-run stress, compaction timing | M12-0 |
| M12-3 | Operational runbook: startup, shutdown, backup schedule, incident response | M12-1 |
| M12-4 | Integration: the full system under one entry point | M12-2 |
| M12-5 | Documentation completeness: every public function documented | M12-3 |
| M12-6 | Production readiness demo + v1.0.0 release | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance =
  commands exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v12**; envelope stays v1; all eleven demos stay green.
- **No new features** — M12 is hardening, measurement, and documentation.
- **Read-only operations must be read-only** — verified by mtime checks.
