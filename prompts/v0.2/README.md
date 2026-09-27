# harnessOS v0.2 — Prompt Chain (real model, new syscalls, pass-by-reference)

Five work orders (V0–V4) that take Milestone 0 to v0.2. Same rules as M0:
one prompt per session, in order, repo carries all state (`SPEC.md` frozen
contract, `PROGRESS.md` build journal), acceptance = commands exit 0.

## venv policy (new for v0.2 — applies to every prompt)

- Milestone 0 was stdlib-only; **v0.2 introduces dependencies via a virtualenv**.
- All tests and demos run through `.venv/bin/python` — **never** the system
  interpreter. Dependencies are added **only** through `requirements.txt`
  (pinned), installed with `.venv/bin/pip install -r requirements.txt`.
- `.venv/` is gitignored. `bash scripts/test.sh` is the single entry point for
  every acceptance run.
- After V0, `requests` may be imported. Nothing else without a new prompt.

## Versioning rule

- SPEC.md bumps to **v2, additively only**: new capability fields, new intent
  kinds, artifact handles. The journal envelope (`v: 1`) and all M0 record
  types are untouched.
- **Replay compatibility is a gate**: `demo/three_beats.py` and the M0 suite
  must stay green through every prompt. If a change breaks them, the change is
  wrong.

## Execution order

| Prompt | Component | Exit criterion |
|---|---|---|
| V0 | venv bootstrap | suite green via `scripts/test.sh` |
| V1 | new syscalls + capability model v2 | SSRF/path table tests green |
| V2 | pass-by-reference + context budget | big outputs become handles; context ≤ budget |
| V3 | real model seam + turn budget | fixture-server run completes; no live HTTP in tests |
| V4 | demo v2 + audit close-out | research-lite demo + three-beats still green |
