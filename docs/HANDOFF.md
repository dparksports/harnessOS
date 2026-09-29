# harnessOS — New-Session Handoff

Read this first. It compresses everything a fresh session needs: what the
system is, where it stands, how it is built, and what is open. Companion
documents: [`AUDIT.md`](AUDIT.md) (known bugs and gaps),
[`../PROGRESS.md`](../PROGRESS.md) (the build journal),
[`../SPEC.md`](../SPEC.md) (the frozen protocol).

## What harnessOS is

An operating system for AI agents, built **ledger-first**. It has no kernel
in the classic sense: the trusted base is a pure-function **reference
monitor** (`decide(intent, capabilities) → admit | deny | ask`) plus an
**append-only, hash-chained journal**. Agents never execute anything — they
propose *intents*; admitted intents run in a sandboxed *effector*; every
proposal, decision, effect, and human decision is journaled. Two pipes are
governed: the **write pipe** (M0, effects) and the **believe pipe** (M5,
claims → facts). Models, skills, workflows, and facts are all immutable,
content-addressed, lineage-linked registry artifacts.

**Status (2026-09-27):** M0–M9 complete, executed from prompt chains,
pushed to `dparksports/harnessOS`. 221 tests green, 10 demos passing.
M10 prompts written (not executed). See `PROGRESS.md` for the full ladder.

## The milestone ladder

| Milestone | Thesis | Chain | Status |
|---|---|---|---|
| M0 | the kernel is a protocol: monitor + ledger | `prompts/` P0–P6 | done, pushed |
| v0.2 | real model seam, syscalls, pass-by-reference, budgets | `prompts/v0.2/` V0–V4 | done, pushed |
| M1 | many runs, bounded: scheduler, fan-out, quotas→profiler | `prompts/m1/` M1-0…5 | done, pushed |
| M3 | the model subsystem: registry, TrainJob, gates, adapters, router | `prompts/m3/` M3-0…6 | done, pushed |
| M4 | experience: memory index, distiller, skills, fork | `prompts/m4/` M4-0…6 | done, pushed |
| M5 | the believe pipe: claims, verifiers, approval queue, facts | `prompts/m5/` M5-0…6 | done, pushed |
| M6 | the platform: manifests, engine, packages, endpoints, console, projects | `prompts/m6/` M6-0…6 | done, pushed |
| M7 | the fast path: prefix discipline, memoization, tiering, quotas, bench | `prompts/m7/` M7-0…6 | done, pushed |
| M8 | resilience: compaction, backup, chaos matrix, migrations, doctor | `prompts/m8/` M8-0…5 | done, pushed |
| M9 | convergence: audit closure, memory coverage, gate facts, tiering, grants, signing | `prompts/m9/` M9-0…6 | done, pushed |
| M10 | 1.0: packaging, LLM verifiers, preemption, real backends, merging, ADRs | `prompts/m10/` M10-0…6 | **prompts written, not executed** |

Note: there is no M2 chain — the believe-pipe concept was originally
sketched as "M2" and deliberately deferred twice; it landed as M5.
The numbering gap (no M2 chain) is intentional and documented.

## Architecture map

| Component | File | Notes |
|---|---|---|
| Protocol | `src/protocol.py` | envelope validation, canonicalization, hashing, intent schemas, claim ids |
| Ledger | `src/ledger.py` | append-only JSONL, sha256 prev-hash chain, `O_APPEND` + `fsync`, torn-tail repair, `reload()`, `compact_journal` |
| Monitor | `src/monitor.py` | pure `decide()`; `ask` verdicts via `ask_on` policy; `train.start` budget checks via archspec |
| Effector | `src/effector.py` | executes *admitted* intents only; workspace-scoped; claims, receipts, `reobserve()` for verifiers |
| Agent loop | `src/agent.py` | context → model → intent → monitor → effect; replay/resume; turn cache; tier dispatch; skill expansion; claim recording |
| Model seam | `src/model.py` | `CannedModel` (deterministic), `TieredCannedModel`, `OpenAICompatModel` (env-configured, dual-tier via `model_for`) |
| Context | `src/context.py` | `[GOAL]/[CAPABILITIES]/[MEMORY]/[RESULTS]/[FACTS]/[QUARANTINE]/[HISTORY]` sections; 8 KB budget; `assert_stable` |
| Scheduler | `src/scheduler.py` | RunSpec/RunManager; system ledger; train jobs; workflows; projects; quotas; spawn; fork |
| Registry | `src/registry.py` | content-addressed artifacts, lineage, packages, facts, gates, signing, gate_status |
| Memory | `src/memory.py` | derived search index over journals (rebuild guarantee) |
| Verifiers | `src/verifiers.py` | claim chains: schema, size, spot re-exec, registered source |
| Profiler | `src/profiler.py` | token attribution, prefix share, top lever |
| Learning | `src/learning.py` | cost curves (naive vs optimized) |
| Tiering | `src/tiering.py` | routine/complex classification |
| Bench | `src/bench.py` | regression gate vs committed baseline |
| Chaos | `src/chaos.py` | systematic crash-at-every-seq matrix |
| Migrations | `src/migrations.py` | ordered additive journal transforms |
| Doctor | `src/doctor.py` | namespace health verification |
| Backup | `src/backup.py` | hash-manifested backup/restore |
| Server | `src/server.py` | `POST /run` endpoints (localhost) |
| CLI | `src/cli.py` | replay, profile, search, cost-curve, approvals/approve/reject, facts, serve, ps, logs, cat, grant, revoke, projects, compact, backup, restore, doctor, stats |
| Demos | `demo/` | three_beats (M0), research_lite (v0.2), team_demo (M1), model_lifecycle (M3), experience_demo (M4), poison_demo (M5), platform_demo (M6), speed_demo (M7), resilience_demo (M8), convergence_demo (M9) |

## How to operate

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
bash scripts/test.sh                              # 221 tests
python3 demo/three_beats.py                       # the thesis demo
.venv/bin/python demo/speed_demo.py               # the fast-path demo
.venv/bin/python src/cli.py replay <journal>      # audit trail
.venv/bin/python src/cli.py profile <journal>     # token attribution
.venv/bin/python src/cli.py doctor [runs_dir]     # all journals verified
.venv/bin/python src/cli.py stats [runs_dir]      # token totals, claims
.venv/bin/python src/cli.py search <query>        # memory search
```

Demos each use their own namespace under `runs/` and are idempotent
(`runs/` is gitignored; the poison/speed demos wipe their namespaces).

## Conventions and hard-won gotchas

1. **The prompt-chain discipline.** Milestones are built from five-field
   prompts (Context / Scope / Contract / Acceptance / Guardrails) in
   `prompts/<milestone>/`, executed strictly in order, one per session. The
   repo carries all state: a fresh session reads `SPEC.md` + `PROGRESS.md`
   and can execute any prompt. Acceptance = commands exit 0.
2. **The journal is the truth.** All read paths re-read from disk
   (`Registry._all_records`, `Ledger.reload`); in-memory views go stale when
   other instances append. Never trust a loaded records list across writers.
3. **`O_APPEND` is load-bearing.** `Ledger.open` opens with `O_APPEND`;
   removing it lets multi-instance writers overwrite sibling records
   (this bug happened — see PROGRESS M3 close-out). `reload()` must share
   the append lock (`_applied_capabilities` holds it; see M6 close-out).
4. **Content addressing aliases names.** Identical content published under
   two names shares one artifact id; `Registry.all()` returns one entry per
   *name* (names are the access identity).
5. **At-least-once effects.** Resume re-executes dangling admitted effects;
   effectors must be re-run safe. A claim-parked run defers its
   `effect.executed` record to the resume path (see AUDIT #4).
6. **Determinism rules.** Canned runs use a logical clock + fixed run ids;
   training is seeded; byte-identical journals are asserted in tests.
   Demo namespaces are wiped at start.
7. **Every capability was granted; every denial is on the record.** Demos
   must show grants, and the audit trail must trace effects to them.
8. **Secrets never enter journals.** Model config lives in env vars.
9. **Compatibility gates.** All ten demos stay green through every change;
   `verify_chain` failures are kernel bugs, not test flakes.
10. **The chaos matrix is the resume proof.** M8-2 proves kill-and-resume at
    every seq position deterministically. A planted semantic break is
    detected. This supersedes single-point timing-based tests.

## Open items

- Known bugs and incomplete promises: [`AUDIT.md`](AUDIT.md) —
  the P1/P2/P3 items remaining after M9.
- M10 chain (`prompts/m10/`): ready to execute — packaging, LLM verifiers,
  preemption, NumPy trainer backend, model merging, ADRs, release demo.
- After M10: real model backends behind the Trainer/`model_for` seams,
  signing infrastructure, cross-project federation (all deferred with
  rationale in the milestone READMEs).

## License

Apache-2.0 — © 2026 Dan Park. Repo: `dparksports/harnessOS` (private).
