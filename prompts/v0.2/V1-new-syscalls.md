# V1 — New syscalls and capability model v2

## Context
Read `PROGRESS.md`, `SPEC.md` (now with the Tooling section), and
`prompts/v0.2/README.md`. Available: M0 components + venv. Build against the
frozen envelope; do not change M0 record types.

## Scope
1. **SPEC.md → v2 (additive)** — record the following, then implement:
   - Capabilities: `{"allow_commands": [...], "allow_read_paths": [...],
     "allow_domains": [...]}`.
   - New intents:
     - `read_file {path, offset?, length?}` — ranged read, workspace-relative
       by default; absolute paths allowed only under an `allow_read_paths` dir.
     - `list_dir {path?}` — sorted entries with sizes.
     - `fetch_url {url}` — HTTP/HTTPS GET.
2. **Monitor v2 rules** (`src/monitor.py`, still a pure function):
   - `read_file`/`list_dir`: deny absolute paths unless under an
     `allow_read_paths` entry; deny `..` and empty paths as before.
   - `fetch_url`: scheme must be `http`/`https`; the `host:port` must match an
     `allow_domains` entry (bare host means ports 80/443). Loopback/private/
     link-local hosts are denied **unless** explicitly allowed by an entry —
     an explicit capability grant wins (fixtures need 127.0.0.1).
   - Unknown kinds still denied.
3. **Effector** (`src/effector.py`): implement the three effects.
   `fetch_url` uses `urllib.request` (stdlib), 10s timeout, body capped at
   1 MB (over-cap → error receipt); receipts are plain dicts as before.

## Contract
Journal envelope and M0 record types untouched. `decide()` remains pure —
no I/O, no fetches. The fetch executes only after admission.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New table tests: `127.0.0.1` denied by default; `169.254.169.254` denied;
`ftp://` denied; non-allowlisted domain denied; allowed domain admitted
(capability `domain:<host>`); `read_file ../x` denied; absolute path admitted
only under `allow_read_paths`. Plus one live effector test fetching from a
localhost fixture (explicitly allowed).

## Guardrails
Additive only. No `requests` yet (V3) — fetch is stdlib `urllib`. Update
`PROGRESS.md`.
