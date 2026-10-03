# harnessOS Milestone 27 — Prompt Chain (the readable OS)

Six work orders (M27-0 … M27-5). Thesis: **the ledger exists to be read —
every run can be told as a plain-language story, every decision explained
in a sentence, and every project rendered as a trust receipt a
non-technical reader can audit.**

M26 certified the machinery. M27 builds its voice: the accountability
that makes this OS a new breed is only real if the people who depend on
it — not just its engineers — can read the books.

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M27-0 | The story renderer: journal → plain-language narrative + the trust receipt | — |
| M27-1 | Plain-language decisions: every denial, ask, and approval as one honest sentence | M27-0 |
| M27-2 | The readable CLI: `harness story`, `harness receipt`, `harness explain` | M27-1 |
| M27-3 | The project report: `harness report` — a digest a non-technical stakeholder reads | M27-2 |
| M27-4 | The story demo and the one-page trust receipt handout | M27-3 |
| M27-5 | Close-out: docs, release v2.7.0, all demos green | all |
