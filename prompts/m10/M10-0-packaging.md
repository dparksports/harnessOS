# M10-0 — Packaging: from repo to installable product

## Context
Read `PROGRESS.md`, `SPEC.md` (v9), `prompts/m10/README.md`.

## Scope
1. **`pyproject.toml`** — name `harnessos`, version `0.9.0` (single-sourced
   from `src/harnessos/__init__.py`), dependencies pinned
   (`requests==2.32.3`, `numpy==1.26.4` — the first NumPy release of M10-3
   lands in the same prompt-set, add it in M10-3 instead if it arrives
   later), Python `>=3.9`.
2. **Package layout**: a thin `src/harnessos/__init__.py` re-exporting the
   public names; `src/` modules move under `src/harnessos/` with imports
   updated; `demo/` and `test/` updated to the new import paths.
3. **Entry points**: `harnessos = harnessos.cli:main` so `harnessos
   replay|profile|search|...` works from the venv without the `src.cli`
   path.
4. **Version single-source**: `__version__` in the package; SPEC.md notes
   the mapping (protocol v1 envelope is independent of package version).
5. All eight demos + the suite pass through the installed console script.

## Contract
Pure refactoring — zero behavior change. Every existing test passes
unchanged except import paths.

## Acceptance
```
.venv/bin/pip install -e .
bash scripts/test.sh
harnessos replay runs/demo-run/journal.jsonl   # entry point works
```

## Guardrails
No new features in this prompt. Update `PROGRESS.md`.
