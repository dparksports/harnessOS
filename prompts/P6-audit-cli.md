# P6 — Audit CLI: `replay`

## Context
Read `PROGRESS.md` and `SPEC.md`. Available: P0–P5; the demo journal at
`runs/demo-run/journal.jsonl` (produced by `demo/three_beats.py` — run the demo
first if it does not exist). Build against them; do not modify them.

## Scope
Implement `src/cli.py` — `python3 src/cli.py replay <journal.jsonl>`:

1. Load records and `verify_chain`; on a broken chain, print the offending seq
   and exit 1.
2. Print a table: seq, type, and a key detail per type (goal for `run.started`;
   turn index for `model.turn`; intent summary for `intent.*`;
   `argv`/`path` + exit code or bytes for `effect.executed`; answer for
   `run.finished`).
3. Print an **audit trail** section: for every `effect.executed`, trace
   effect → its `intent.admitted` → the matching capability grant from
   `run.started` — one line per effect, e.g.
   `effect #7: write_file hello.txt ← admitted by workspace-root grant (run.started #0)`.
4. Print denied intents with their reasons (the audit shows refusals too).
5. Exit 0.

## Contract
Frozen: everything from P0–P5. The CLI is read-only — it never appends.

## Acceptance
```
python3 demo/three_beats.py            # produce the journal if needed
python3 src/cli.py replay runs/demo-run/journal.jsonl   # exits 0, audit trail printed
python3 -m unittest discover -s test -v                 # full suite still green
```

## Guardrails
Stdlib only. Read-only. The audit output is the product's thesis made visible —
every effect traces to a capability grant, every denial is on the record. Update
`PROGRESS.md` with the final Milestone 0 summary.
