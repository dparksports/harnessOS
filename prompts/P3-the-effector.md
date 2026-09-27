# P3 — The effector

## Context
Read `PROGRESS.md` and `SPEC.md`. Available: protocol, ledger, monitor
(`src/protocol.py`, `src/ledger.py`, `src/monitor.py`). Build against them;
do not modify them.

## Scope
Implement `src/effector.py`:

- `class Effector(workspace)` — creates `workspace` and `workspace/artifacts/`
  on construction. `execute(intent: dict, intent_id: str) -> receipt: dict`.
  The effector executes **admitted** intents only; admission is the caller's
  job (the agent loop journals the admission *before* calling execute).
- `write_file` → receipt `{kind: "write_file", path, bytes_written}`; writes
  relative to the workspace.
- `run_command` → run `argv` via `subprocess.run` with `cwd=workspace`,
  `timeout=10`, capture output; write stdout/stderr to
  `artifacts/<intent_id>.stdout.txt` / `.stderr.txt`; receipt
  `{kind: "run_command", argv, exit_code, stdout_ref, stderr_ref}` (refs are
  workspace-relative paths; `None` if the stream was empty). On timeout or
  spawn failure, receipt carries `error` instead of `exit_code`.
- Receipts are plain dicts — journaling them is the caller's job.

Tests in `test/test_effector.py`:
1. `write_file` creates the file and returns correct `bytes_written`.
2. `run_command ["echo", "hi"]` → exit 0, stdout_ref file contains `hi`.
3. Non-zero exit propagates into the receipt.
4. Nothing escapes the workspace (artifacts land under it).

## Contract
Frozen: everything from P0–P2. The effector never reads capabilities and never
decides — the monitor's verdict is a precondition, not a suggestion.

## Acceptance
```
python3 -m unittest discover -s test -v   # all pass, including test_effector
```

## Guardrails
Stdlib only. No sandbox frameworks — the allowlist + scoped workspace is the POC
boundary. The effector is synchronous and blocking; that is fine for now. Update
`PROGRESS.md`.
