# harnessOS Milestone 0 — Prompt Chain

Seven work orders (P0–P6) that build the Milestone 0 POC: a real ledger protocol,
monitor, effector, agent loop, and the three-beat demo (admit / deny / kill -9 resume).

## How to run the chain

1. Execute prompts **strictly in order**, one per agent session (or sequentially in one).
2. Each prompt is self-contained: the repo carries all state via `SPEC.md` (frozen
   protocol) and `PROGRESS.md` (build journal). A session reading only the repo can
   execute any prompt.
3. A prompt is done only when its **Acceptance** commands exit 0. If they fail, fix
   within scope and re-run the same prompt — prompts are idempotent.
4. Never change components covered by earlier prompts (see each prompt's Contract).
5. Every prompt ends with: update `PROGRESS.md`.

## Ground rules (apply to every prompt)

- Python 3.9, **stdlib only** — no pip installs, no third-party packages.
- The ledger is append-only; never rewrite or reinterpret existing journal formats.
- `SPEC.md` is the contract. Changing it requires an explicit version bump
  (`v:` field) plus a migration note in `PROGRESS.md`.
- Determinism: canned-model runs use a logical clock and fixed run IDs so journals
  are byte-identical across runs.
