# harnessOS Milestone 30 — Prompt Chain (the shipped OS)

Six work orders (M30-0 … M30-5). Thesis: **the OS leaves the repo —
installable as a real package with a real entry point, versioned for the
long term, with an upgrade path proven on old journals.**

Twenty-nine milestones built the machine; M30 ships it. Fittingly, the
release is **v3.0.0** — the version and the milestone arrive together.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M30-0 | The package: `pyproject.toml` with a `harness` console script; version single-sourced | — |
| M30-1 | The version contract: changelog, semver discipline, per-release migration registration | M30-0 |
| M30-2 | The install smoke: fresh venv, installed script, day-1 flow end to end | M30-0 |
| M30-3 | The upgrade path: a v2.8-era journal migrates and verifies under the new release | M30-1 |
| M30-4 | The ship demo: build, install fresh, onboard, run, report — all from the installed package | M30-2–3 |
| M30-5 | Close-out: docs, release v3.0.0, all demos green | all |
