# V0 — venv bootstrap

## Context
Read `PROGRESS.md`, `SPEC.md`, and `prompts/v0.2/README.md`. Milestone 0 is
complete: 25 tests green, three-beat demo passing. The repo is currently
stdlib-only Python 3.9. This prompt ends the stdlib-only era in exactly one
controlled way.

## Scope
1. `python3 -m venv .venv` (committed convention, not committed content).
2. `requirements.txt` — one pinned line: `requests==2.32.3`.
3. `.venv/bin/pip install -r requirements.txt`.
4. `.gitignore`: add `.venv/`.
5. `scripts/test.sh` (executable):
   ```bash
   #!/usr/bin/env bash
   set -euo pipefail
   exec .venv/bin/python -m unittest discover -s test -v
   ```
6. `SPEC.md`: add a **Tooling** section stating the venv policy
   (`.venv/bin/python` for everything; deps only via pinned `requirements.txt`).
7. `PROGRESS.md`: v0.2 section started.

## Contract
Nothing in `src/` or `test/` changes — zero behavior change in this prompt.

## Acceptance
```
bash scripts/test.sh          # 25 tests OK, run by .venv/bin/python
git check-ignore .venv        # exits 0
.venv/bin/pip list            # shows requests==2.32.3
```

## Guardrails
One dependency, pinned. No code imports `requests` yet (that is V3). System
Python stays untouched. Update `PROGRESS.md`.
