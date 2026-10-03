# harnessOS — New-Session Handoff

Read this first. It compresses everything a fresh session needs: what the
system is, where it stands, how it is built, and what is open. Companion
documents: [`AUDIT.md`](AUDIT.md) (findings register — zero open items,
plus documented limitations), [`../PROGRESS.md`](../PROGRESS.md) (the
build journal), [`../SPEC.md`](../SPEC.md) (the frozen protocol),
[`../docs/CAPABILITIES.md`](CAPABILITIES.md) (capability map).

## What harnessOS is

An operating system for AI agents, built **ledger-first**. It has no kernel
in the classic sense: the trusted base is a pure-function **reference
monitor** (`decide(intent, capabilities) → admit | deny | ask`) plus an
**append-only, hash-chained journal**. Agents never execute anything — they
propose *intents*; admitted intents run in a sandboxed *effector*; every
proposal, decision, effect, and human decision is journaled. Two pipes are
governed: the **write pipe** (M0, effects) and the **believe pipe** (M5,
claims → facts). Models, skills, workflows, facts, and policy packs are
immutable, content-addressed, lineage-linked registry artifacts. Secrets
never enter the journal (redaction on write, M22-4).

**Status (2026-10-02):** v2.4.0 — M0 through M24 implemented from prompt
chains and pushed to `dparksports/harnessOS` at `9171dae`. 317 tests
green, 25 demos passing. The M25 chain (`prompts/m25/`, the governance
pack) is **designed, not executed** — the next session's work.

## The milestone ladder

| Milestone | Thesis | Status |
|---|---|---|
| M0 | the kernel is a protocol: monitor + ledger | done |
| v0.2 | real model seam, syscalls, pass-by-reference, budgets | done |
| M1 | many runs, bounded: scheduler, fan-out, quotas | done |
| M3 | model subsystem: registry, TrainJob, gates, adapters, router | done |
| M4 | experience: memory index, distiller, skills, fork | done |
| M5 | believe pipe: claims, verifiers, approval queue, facts | done |
| M6 | platform: manifests, engine, packages, endpoints, projects | done |
| M7 | fast path: prefix discipline, memoization, tiering, replay | done |
| M8 | resilience: compaction, chaos matrix, migrations, doctor | done |
| M9 | convergence: audit closure, gate facts, signing | done |
| M10 | 1.0 graduation: LLM verifiers, preemption, NumPy, merging, ADRs | done |
| M12 | production readiness: metrics, security, runbook, integration | done |
| M13 | scale & federation: gossip, remote dispatch, scale tests | done |
| M14 | learning OS: auto-discovery, auto-tuning, auto-chaos | done |
| M15 | self-sustaining: maintenance cycle, dashboard | done |
| M16 | v2.0.0 definitive release | done |
| M17 | connected system: API, webhooks, client, delegation | done |
| M18 | extensible OS: plugin architecture | done |
| M19 | social OS: negotiation, messages, reputation | done |
| M20 | v2.1.0 grand integration: every subsystem in one scenario | done |
| M21 | v2.1.1 debt retirement: zero open audit items | done |
| M22 | v2.2.0 living models: real providers, no fixture-only paths | done |
| M23 | v2.3.0 always-on OS: schedules, triggers, durable waiting | done |
| M24 | v2.4.0 operator console: the `harness` CLI | done |
| M25 | governance pack: policy as tested, explainable artifacts | **prompts written, not executed** |

Numbering note: there is no M2 or M11 chain in `prompts/` (the M2 concept
landed as M5; M11's content was folded into M9/M10 work). This is
intentional and documented.

## Architecture map

| Component | File | Notes |
|---|---|---|
| Protocol | `src/protocol.py` | envelope, canonicalization, hashing, intent schemas, claim ids, `redact()` (M22-4) |
| Ledger | `src/ledger.py` | JSONL, sha256 chain, `O_APPEND`+fsync, torn-tail repair, internal locking (M21), compaction |
| Monitor | `src/monitor.py` | pure `decide()`; `ask_on` escalation; unattended fail-closed guard (M23-3); `run.wait` branch |
| Effector | `src/effector.py` | admitted intents only; eval gates with dataset sha256 pinning (M21); model merge; social effects |
| Agent loop | `src/agent.py` | replay/resume with `redelivers` journaling (M21); turn cache; tier dispatch; skills; parking (M23-2) |
| Model seam | `src/model.py` | `CannedModel`, `TieredCannedModel`, `OpenAICompatModel` (retries, error taxonomy, cost, `from_env`) |
| Scheduler | `src/scheduler.py` | RunManager; train jobs; workflows with grant intersection; parked-run resume (M23-2) |
| Registry | `src/registry.py` | content-addressed artifacts, lineage, gates, packages, signing; tolerant cross-instance reads (M21) |
| Schedules | `src/schedules.py` | cron subset; journaled schedules; idempotent slots; quiet hours (M23-0) |
| Triggers | `src/triggers.py` | journal/file/webhook triggers; per-ref idempotency (M23-1) |
| WatchLoop | `src/watch.py` | one process: schedules + triggers + maintenance; restart-safe (M23-4) |
| Plugins | `src/plugins.py` | custom intent kinds, verifiers, effectors without kernel edits (M18) |
| Federation | `src/federation.py` | gossip facts/skills between instances (M13) |
| Auto | `src/auto.py` | compaction, distillation, budget tuning, chaos scenarios, maintenance cycle, dashboard (M14/M15) |
| Server/Client | `src/server.py`, `src/client.py` | HTTP API with grant postures (None/`{}`/named), bearer auth, webhooks |
| Operator CLI | `src/harness_cli.py` | one command surface, `--json`, exit codes 0/1/2 (M24); legacy `src/cli.py` importable |
| Demos | `demo/*.py` | 25 demos, one per thesis; each PASSes standalone |

## How to operate

```bash
bash scripts/test.sh                        # 317 tests
for d in demo/*.py; do .venv/bin/python $d; done   # all PASS
.venv/bin/python src/harness_cli.py --help  # the operator console
.venv/bin/python demo/grand_demo.py         # every subsystem, one scenario
.venv/bin/python demo/security_audit.py     # 14 boundaries, all denied
.venv/bin/python demo/perf_profile.py       # 8 optimizations measured
```

Demo namespaces live under `runs/` (gitignored) and are idempotent.

## Conventions and hard-won gotchas

1. **The prompt-chain discipline.** Milestones are built from five-field
   prompts (Context/Scope/Contract/Acceptance/Guardrails) in
   `prompts/<milestone>/`. The user's pattern: "design the new milestone's
   prompts, implement the previous milestone's chain." Acceptance =
   `bash scripts/test.sh` green + all demos PASS, then commit, tag, push.
2. **The journal is the truth.** Read paths re-read from disk; the Ledger
   is internally locked (M21); lazily-opened ledgers must be `open()`ed
   before reading (the M24 CLI bug). Archives from compaction are
   independent chains bridged by `journal.snapshot` — verify per file,
   never concatenate archives with the active journal.
3. **`O_APPEND` is load-bearing** (M3 bug); `reload()` must share the
   append lock (M6 bug); concurrent lazy `open()` duplicates records
   without the Ledger's internal lock (M21 bug).
4. **Capability contracts must be type-explicit.** The M20 bug: the agent
   treated `cache_policy` as "any truthy value" while the scheduler
   required a dict. The M21 bug: an empty grants dict leaked full
   manifest caps because "no key" was conflated with "operator trust."
   Postures: `None` = trust, `{}` = nothing, `{...}` = named.
5. **At-least-once effects are journaled.** Resume names its redeliveries
   (`run.resumed.redelivers`, M21-4). Effectors must be re-run safe.
6. **Determinism rules.** Logical clocks, seeded training, fixed run ids;
   workflow run ids are deterministic for the first submission and
   suffixed on collision (M21 O3).
7. **Compatibility gates every change.** All demos stay green;
   `verify_chain` failures are kernel bugs, not flakes. New kernels of
   truth (schedules/triggers journals) get their own verify in demos.
8. **Secrets never enter journals.** `Ledger.append` redacts secret-shaped
   strings on write; provider credentials come from env only
   (`OpenAICompatModel.from_env`).
9. **Training stabilization.** Both trainers center/scale features
   internally (M8, re-fixed for NumPy in M22 — the convergence harness
   caught the naive-GD divergence). Checkpoints live in normalized
   space; returned weights are original-scale.

## Open items

- **M25 chain ready** (`prompts/m25/`): policy packs as registry
  artifacts, monitor wiring, vector-gated verification, explain,
  lifecycle, demo, v2.5.0.
- Known limitations and waived findings: [`AUDIT.md`](AUDIT.md) — zero
  open defects; the "documented limitations" section lists what is
  deliberately not built (live-vendor testing, tensor-level merging,
  multi-node watch loops, plain-text localhost HTTP, cron subset).
- After M25 candidates (not yet designed): distributed watch loops /
  journal merge, policy CLI commands, real-vendor certification run.

## License

Apache-2.0 — © 2026 Dan Park. Repo: `dparksports/harnessOS` (private).
