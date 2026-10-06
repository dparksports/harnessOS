# harnessOS Milestone 54 — Prompt Chain (the idempotency key)

**a retried submit with the same idempotency key returns the same run — the ledger, not the caller's optimism, deduplicates.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M54-0 | idempotency keys | RunSpec gains idempotency_key; submit journals run.idempotent and returns the existing run_id when the key was seen. |
| M54-1 | tests and close-out | double-submit returns one run; release **v2026.10.5.15** tagged. |
