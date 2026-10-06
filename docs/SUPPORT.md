# harnessOS Support Matrix (v2026.10.5.14 — LTS)

## Platforms
- macOS (arm64) — primary development and test platform
- Linux (any) — expected to work; the kernel is stdlib-only

## Python
- 3.9 — minimum and test target
- Third-party packages: `requests` (provider driver, lazy-loaded),
  `numpy` (trainer backend, lazy-loaded). The kernel and day-1 flows
  need neither.

## Entry points
- `harness` — the operator console (primary)
- `harnessos` — legacy entry point, deprecated, announces its successor

## What the LTS line promises
- The journal envelope stays v1; migrations are additive-only
- All 44 demos stay runnable; the suite stays green
- `harness selfcheck` verifies an installed or repo tree in one pass
- Attestations produced by this line verify with the external verifier
  indefinitely (the format is stdlib-parseable)

## Resting state at the LTS mark
- 44 milestones implemented (M0–M44), each with a prompt chain, tests,
  and a demo
- 483 tests green; 44 demos PASS; 30 tags
- The standing mandate: the loop continues — design the next milestone,
  implement the previous, publish, repeat.
