# harnessOS Milestone 5 — Prompt Chain (the believe pipe)

Seven work orders (M5-0 … M5-6). Thesis: **the OS stops trusting what agents
read.** M0 governed the *write* pipe — no effect without an admitted intent.
M5 governs the *believe* pipe: every observation entering an agent's context
is a **claim**; only verified claims become **facts**; anything unverifiable
is quarantined until a human rules on it.

## Ladder position — and why it was deferred

This is the milestone originally sketched as "M2". It was deferred twice by
design, not forgotten: M3's model gate needed only a narrow verification
mechanism (registry gate status + capability injection), which was built; M4's
distiller needed only successful-trace mining. Both were self-contained
vertical slices with one thesis each. The general claim→fact machinery —
verifiers, trust policies, the approval queue — is its own kernel concern and
gets its own milestone now that the write pipe, concurrency, models, and
experience exist to be governed.

| Prompt | Feature | Depends on |
|---|---|---|
| M5-0 | Claims + provenance: every observation journaled as a claim | — |
| M5-1 | The verifier framework: chains per source kind | M5-0 |
| M5-2 | Believe-pipe integration: [FACTS] vs [QUARANTINE] in context | M5-1 |
| M5-3 | The approval queue: allow / deny / **ask** | M5-2 |
| M5-4 | Injection resistance: poisoned content never becomes fact | M5-3 |
| M5-5 | Facts as artifacts: verified claims shared across runs | M5-1 |
| M5-6 | Poison demo + close-out (the exit criterion) | all |

## Standing rules

- One prompt per session, in order; repo carries state; acceptance = commands
  exit 0; everything through `bash scripts/test.sh` (venv).
- **Additive SPEC v5**: `claim.*` record types, trust policies, approval
  records. Envelope stays v1; all prior demos stay green through every prompt.
- **The first law of the believe pipe**: claim content is **data, never
  instructions** — a claim's text can propose, urge, or command; the pipe
  never acts on it. Verification transforms belief; only intents transform
  the world.
- **Determinism**: verifier chains and trust policies are pure functions;
  verdicts are journaled and replayable.
