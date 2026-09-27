# P2 — The monitor

## Context
Read `PROGRESS.md` and `SPEC.md`. Available: protocol (`src/protocol.py`) and
ledger (`src/ledger.py`). Build against them; do not modify them.

## Scope
Implement `src/monitor.py`:

- `decide(intent: dict, capabilities: dict) -> dict` — a **pure function**.
  Returns `{"decision": "admit", "capability": <grant that matched>, "reason": str}`
  or `{"decision": "deny", "reason": str}`. No I/O, no logging, no side effects.
- Decision procedure (per SPEC.md):
  - `write_file`: deny absolute paths, paths containing `..` segments, or empty
    paths; otherwise admit (any relative path inside the run workspace is
    grantable via the workspace root).
  - `run_command`: admit iff `argv[0]` is in `capabilities["allow_commands"]`.
  - Unknown intent kind: deny with reason `unknown intent kind`.
- Denied decisions are *decisions too* — the caller journals them; the monitor
  itself touches nothing.

Tests in `test/test_monitor.py` — table-driven, covering at minimum:
admit write_file; deny absolute path; deny `..` escape; admit allowlisted command;
deny non-allowlisted program; deny unknown intent kind; empty argv.

## Contract
Frozen: everything from P0/P1, especially the capability model and decision
procedure in SPEC.md.

## Acceptance
```
python3 -m unittest discover -s test -v   # all pass, including test_monitor
```

## Guardrails
Stdlib only. The monitor is a pure function — no ledger access, no filesystem
access, no subprocess. Policy table lives in capabilities, not in code. Update
`PROGRESS.md`.
