# harnessOS Milestone 21 — Prompt Chain (the debt retirement)

Seven work orders (M21-0 … M21-6). Thesis: **no known defect survives —
every open audit item is fixed, tested, or explicitly waived with a
written rationale.**

M20 proved the subsystems integrate. M21 retires the debt the journey
accumulated: the open items in `docs/AUDIT.md` (O1, O3–O8, O10) plus a
fresh sweep so nothing discovered during M20 escapes.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M21-0 | The audit sweep: regenerate the open-defect register from code | — |
| M21-1 | Wire server grants: caller_capabilities enforced end-to-end | M21-0 |
| M21-2 | Concurrency closure: run-id collision + registry cross-instance race | M21-0 |
| M21-3 | Audit completeness: double-fetch visibility, claim redundancy, eval data hash | M21-0 |
| M21-4 | Policy cleanup: train-intent budget coverage, assert_stable decision | M21-0 |
| M21-5 | The verification: suite + chaos + all demos green, waiver register | M21-1–4 |
| M21-6 | Close-out: AUDIT.md zero open items, release v2.1.1 | all |
