# harnessOS Milestone 50 — Prompt Chain (the audit export)

**`harness audit-export <run>` — one self-contained bundle: the run's journal records, the chain verdict, and a Merkle root manifest, ready for an auditor's inbox.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M50-0 | the bundle | `audit_export(runs_dir, run_id)` — records + chain verdict + Merkle manifest, one JSON. |
| M50-1 | the CLI | `harness audit-export <run> [--out file]` with the exit-code contract. |
| M50-2 | tests and close-out | the bundle re-verifies via the external verifier's chain logic; release **v2026.10.5.11** tagged. |
