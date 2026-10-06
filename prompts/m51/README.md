# harnessOS Milestone 51 — Prompt Chain (the metrics v2)

**metrics grow up — run duration histograms, per-workflow run counters, and budget consumption gauges join the export.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M51-0 | new families | `export_metrics` gains run-duration histogram buckets, per-workflow counters, and budget-consumption gauges. |
| M51-1 | tests and close-out | the new families appear after real runs; release **v2026.10.5.12** tagged. |
