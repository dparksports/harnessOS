# harnessOS

**An operating system for AI agents, built ledger-first.**

harnessOS is not a kernel and has no kernel. It is a *protocol*: a tiny
**reference monitor** plus an **append-only, hash-chained journal**. Agents never
execute anything themselves — they propose **intents**; the monitor admits or
denies them against per-run **capabilities**; an admitted intent is executed in a
sandboxed **effector**; and every proposal, decision, effect, and receipt is
journaled durably. The result: every side effect is attributable to a capability
grant, every refusal is on the record, and any run can be killed and resumed
exactly where it left off.

**Status: v2026.12.27.1 (Milestone 51 + the code-review fixes)** —
52 milestones designed, 51 implemented and published on the calendar
line: kernel, platform, federation, learning, social OS, grand
integration, debt retirement, living models, the always-on OS, the
operator console, governance, certification, readability, the fleet,
shipping, authoring, the listening edge, the observatory, attestation,
recovery, the economy, the conditional engine, and the edge profile
(fencing, group commit, attenuation, the degradation ladder, typed
devices, egress, self-update). The review's fixes, and what they did
not verify, are in [CHANGELOG.md](CHANGELOG.md) and
[docs/AUDIT.md](docs/AUDIT.md). Python 3.9; stdlib-only kernel; the
suite and demo run on POSIX and win32.

## What it is not (read before any production claim)

The review that produced v2026.10.5.52 fixed defects; these are
boundaries of the design, and no test here covers them:

- **The monitor decides what an agent may ask for; it is not a sandbox.**
  An admitted `run_command` runs as a child of this process under its
  own OS identity. It can read whatever that user can read. The artifact
  store is protected against plain path arguments and symlinks, not
  against a shell, an interpreter, or `cat`. Isolation needs an OS-level
  container around the effector.
- **Grants are bounded per delegation, not conserved across siblings.**
  Each child inherits its parent's remaining grant at the moment it is
  spawned; children spawned in sequence each get that remaining grant.
- **A federated fact is a hint.** A checksum (and, where a key is
  shared, an HMAC) says who published a fact and that it is intact —
  not that it is true. The believe pipe never verifies a local claim
  from a federated one.
- **The HTTP surface is plaintext localhost with bearer auth.**
- **Broker socket & unprivileged worker (opt-in, POSIX).** Read-only CLI
  commands (`run list`, `journal query`, `dashboard`, `search`) now open
  journals with `O_RDONLY` and never create or repair files. For desktop
  consumers, `harness watch --socket /run/harnessos/broker.sock
  [--socket-group <grp>] [--require-seat]` exposes `LIST`, `READ`, and
  `DECIDE` over `AF_UNIX` with peer-credential authentication
  (`SO_PEERCRED` on Linux, `LOCAL_PEERCRED` on macOS/BSD), preserving
  single-writer decisions and failing closed when unauthorized or when
  `--require-seat` has no seat checker. `Effector` records explicit
  `execution_context` metadata (`mode`, `uid`, `gid`, `elevations: []`)
  on `run_command` receipts and accepts opt-in `run_as_user` /
  `run_as_group` on POSIX; per-capability re-elevation remains deferred.

## Quickstart (the operator console)

Everything an operator does goes through one command surface:

```
$ harness init                      # scaffold: config, runs/, sample workflow, first schedule
$ harness run submit --goal "write the onboarding report" --run-id day1 --stub
run_id: day1                        # --stub: a placeholder run that does no work. A real run
outcome: finished                   # takes --model provider or --steps-file <json>; a goal alone runs nothing
$ harness run status day1           # outcome, tokens, answer — from the journal
$ harness approvals decide r9.intent-1.ask.json --approve
$ harness journal verify            # chain check, archives included; exit 2 on break
$ harness metrics | harness doctor | harness dashboard
$ harness schedule add "0 9 * * *" "morning digest" --id morning --stub
$ harness watch --once              # one pass: schedules + triggers + parked runs + maintenance
$ harness backup                    # snapshot; restore with `harness restore <dir>`
```

`harness watch` without `--once` is the always-on loop and does not
return.

Every command takes `--json` for machine-readable output and follows the
exit-code contract (0 ok, 1 usage error, 2 failure). The CLI is a thin
surface over the same modules the kernel uses — nothing bypasses the
ledger.

## The three-beat demo (the exit criterion)

![Three-beat demo journal timeline](docs/three-beats.svg)

```
$ python3 demo/three_beats.py
BEAT 1  admit + execute:  intent intent-1 wrote hello.txt (21 bytes), receipt journaled at seq 4
BEAT 2  deny:             intent intent-2 (curl) denied — "program 'curl' not in allow_commands"
BEAT 3a killed -9 mid-run: dead at 11 records, no run.finished; sleep intent left dangling by design
BEAT 3b resumed + completed: run.resumed at seq 11 (from_seq 10), re-executed the dangling sleep, finished at seq 18
chain OK: 19 records, every effect traced to an admission, every denial on the record

THREE-BEAT DEMO: PASS
```

A real child process, a real SIGKILL, and the run resumes from the journal —
including re-executing the one effect that was admitted but not yet executed
(at-least-once semantics, documented in [SPEC.md](SPEC.md)).

## Architecture

![harnessOS architecture](docs/architecture.svg)

| Component | File | Role |
|---|---|---|
| Ledger | `src/ledger.py` | Append-only JSONL journal; `fsync` on every append; sha256 prev-hash chain; torn-tail repair; resume cursor |
| Monitor | `src/monitor.py` | `decide(intent, capabilities)` — a pure function. The entire "kernel" |
| Effector | `src/effector.py` | Executes *admitted* intents only: allowlisted subprocesses in a scoped workspace; emits receipts |
| Agent loop | `src/agent.py` | context → model → intent → monitor → effect; journal replay + resume |
| Model seam | `src/model.py` | `CannedModel` (deterministic, offline); an API-backed model drops in behind the same interface |
| Audit CLI | `src/cli.py` | `replay`: verifies the chain, prints the audit trail — effect → admission → capability grant |

## Quickstart

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
bash scripts/test.sh                                     # full suite (venv)
python3 demo/three_beats.py                              # the three-beat kill -9 demo
python3 src/cli.py replay runs/demo-run/journal.jsonl    # audit trail
```

Canned-model runs use a logical clock and a fixed run ID, so two runs produce
**byte-identical journals** — determinism you can test:

```bash
python3 src/run.py --scenario demo && python3 src/run.py --scenario demo && \
  shasum runs/demo-run/journal.jsonl   # same hash both times
```

## The protocol in one paragraph

The journal is JSON Lines, append-only. Every record is
`{v, seq, ts, type, payload, prev, hash}` where `hash = sha256(canonical(payload, prev…))`
and canonical means recursively key-sorted compact JSON. Record types:
`run.started`, `model.turn`, `intent.proposed`, `intent.admitted`, `intent.denied`,
`effect.executed`, `run.resumed`, `run.finished`. Capabilities are
`{allow_commands: [...]}` plus the workspace root for relative file writes. The
full frozen specification — envelope rules, decision procedure, resume semantics,
determinism rules — is [SPEC.md](SPEC.md), and it is language-neutral: the
implementation is disposable, the protocol is the product.

## Repo layout

```
SPEC.md            frozen protocol (the contract)
PROGRESS.md        build journal — what shipped, what it proved
CHANGELOG.md       releases, newest first; docs/AUDIT.md is the findings register
prompts/           P0–P6: the self-contained prompt chain that built this repo
src/               protocol, ledger, monitor, effector, agent loop, model seam, CLI
test/              the suite: 664 tests (662 in CI), 151 of them for the code review
demo/              three_beats.py — real SIGKILL, real resume; one demo per milestone
docs/              infographics (SVG), findings register, runbook, ADRs
tools/             oracle.py, host_contract.py, ci_suite.py, verify_attestation.py
metal/             the bare-metal kernel (Rust) and its host-side contract check
```

## v0.2 — real model, new syscalls, pass-by-reference

- **venv**: all commands run through `.venv/bin/python` (see `SPEC.md` Tooling);
  dependencies only via pinned `requirements.txt`.
- **New syscalls**: `read_file` (ranged), `list_dir`, `fetch_url` — gated by the
  v2 capability model (`allow_read_paths`, `allow_domains`; loopback/link-local
  hosts denied unless explicitly granted).
- **Pass-by-reference**: bodies over `INLINE_LIMIT` (2048 B) live in the
  artifact store; the context gets `ref + 256-char preview`. The journal is
  never truncated. `src/context.py` assembles the model's working set under an
  8 KB budget.
- **Real model**: `OpenAICompatModel` behind the same seam —
  `python3 src/run.py --scenario demo --model real` with
  `HARNESSOS_MODEL_BASE_URL` / `HARNESSOS_MODEL_API_KEY` / `HARNESSOS_MODEL_NAME`.
  One repair retry for invalid output; `max_turns` (20) and optional
  `max_total_tokens` deschedule runaway runs.
- **Demo**: `.venv/bin/python demo/research_lite.py` — read a note, fetch an
  allowed page (3 KB → handle), write a summary; audit trail shows the
  `domain:` grant.

## Milestone 1 — many runs, bounded

- **The system ledger** (`runs/system.journal.jsonl`): the scheduler journals
  itself with the same hash-chained Ledger — `sched.enqueued/dequeued/
  completed` form the authority trail for every run.
- **Concurrent scheduling**: `RunManager.run_all(max_workers=N)` executes runs
  on a worker pool; a crashing run is recorded `failed` and never kills the
  pool.
- **Fan-out with capability narrowing**: the `spawn_run` intent creates child
  runs whose capabilities must be an **explicit subset** of the parent's —
  escalation is denied by the monitor, and children never inherit
  `allow_spawn` (depth level 1).
- **Budgets**: `max_turns` / `max_total_tokens` deschedule runaway runs
  (outcome `budget_exhausted`); token usage is metered on every `model.turn`
  (provider-reported or deterministic estimate).
- **The profiler**: `.venv/bin/python src/cli.py profile <journal>` attributes
  input tokens to context sections ([GOAL]/[CAPABILITIES]/[RESULTS]/[HISTORY])
  and names the top lever. Measurement first; optimization comes later.
- **Demo**: `.venv/bin/python demo/team_demo.py` — a parent fans out three
  children over shared notes; one child runs on a tiny budget and is
  descheduled mid-fan-out; every child's capabilities are verified to be a
  subset of the parent's.

## Milestone 3 — the model subsystem

Agents can create, verify, and compose models as governed artifacts:

- **Registry as a ledger** (`runs/registry.journal.jsonl`): artifacts are
  immutable, content-addressed (`sha256:` of canonical content), lineage-linked
  (`parents`, `created_by`); publishing is journaled and deduplicated.
- **The dry-run compiler**: `ArchitectureSpec` + `check_budget` — training is
  never admitted for a design static analysis can reject.
- **TrainJob as a process**: training runs are journaled
  (`train.started/epoch/checkpoint/finished`), checkpointed to artifacts, and
  **kill -9 resumable** — a resumed run's model is byte-identical to an
  uninterrupted one. `demo/train_worker.py` is the resumable supervisor.
- **The gate and quarantine**: eval suites are versioned artifacts; an
  `eval_report` that passes the declared gate flips a model to `verified`.
  Unverified models are quarantined — usable only by their creator, enforced
  by the monitor via registry-derived `model_access` capabilities.
- **Adapters (copy-on-write)**: `train.finetune` starts from the parent's
  weights and publishes a lineage-linked adapter; the gate suite must include
  a regression check on the parent's training dataset (catastrophic-forgetting
  gate); the parent is immutable by construction.
- **Routing (multi-base)**: a `router` artifact dispatches inputs across
  verified bases (publish-time and runtime fail-closed checks).
- **Trainer seam**: `ToyTrainer` (pure-Python, seeded, internally
  centered/scaled) proves the protocol; real backends slot behind the same
  `train()` contract.
- **Demo**: `.venv/bin/python demo/model_lifecycle.py` — design rejection,
  kill-resume training, verification, adapter extension, multi-base routing.

## Milestone 4 — experience and learning

Runs stop being isolated events — the OS accumulates experience:

- **Memory index** (`src/memory.py`): semantic memory derived from journals —
  derived state with a rebuild guarantee (delete it, it comes back
  byte-identically). `src/cli.py search "<query>"` searches across runs.
- **Recall as a syscall**: `memory.recall` (gated by `allow_memory`) surfaces
  prior-run hits as a `[MEMORY]` context section; recall itself is proposed,
  decided, and journaled like every effect.
- **The distiller** (`src/distiller.py`): mines pairs of successful,
  shape-identical runs into **skill** artifacts — differing literals become
  deterministic `{{param}}` slots; failures never distill.
- **Skills are macros through the monitor**: `skill.run` expands inline —
  every inner step is a journaled intent admitted against capabilities, and a
  skill's required capabilities must be a subset of the invoker's.
- **Fork / time travel** (`run.fork`): derive a child run from a prefix of an
  old one — copy-on-write journals (parent byte-identical), workspace
  inherited at branch time, `run.forked` lineage record.
- **The learning curve, measured**: `src/cli.py cost-curve <manual>
  <skill>` — the demo shows `decay_ratio ≈ 0.38` for the distilled task
  (fewer turns, no model calls in the inner steps).
- **Demo**: `.venv/bin/python demo/experience_demo.py` — five beats end to end.

## Milestone 5 — the believe pipe

The OS governs *two* pipes now: the write pipe (M0) and the believe pipe.

- **Claims with provenance**: every fetched page and externally-read file is
  journaled as a `claim.observed` record with a content-addressed claim id
  (`sha256` over source + body) — provenance is part of the identity.
- **Verifier chains** (`src/verifiers.py`): `schema_check` → `size_sanity` →
  `spot_reexec` per source kind; `registered_source` short-circuits for
  trusted sources. Verdicts (`verified / rejected / quarantined`) are
  journaled with their method.
- **[FACTS] vs [QUARANTINE]**: verified claims enter the model's context;
  quarantined claims appear only as `claim … — content withheld` lines. The
  journal keeps everything; the asymmetry is in what the model sees.
- **The approval queue**: `ask_on` policy escalates denials to `ask`; runs
  park (`run.waiting`, outcome `waiting`) until an operator runs
  `cli.py approvals` + `approve|reject` — decisions are journaled as
  `decision.human`.
- **Facts as artifacts** (M5-5): verified claims publish to the registry and
  are memoized by claim id — other runs get `fact-cache` verification for
  free; rejected claims can't be laundered by refetching.
- **Demo**: `.venv/bin/python demo/poison_demo.py` — a live prompt-injection
  attempt contained structurally: claim quarantined, injected command denied,
  unfaithful source rejected, human approval accountable.

## Milestone 6 — the platform

Everything before M6 made the OS *correct*; M6 makes it *usable* and
*distributable* — convenience over the same kernel:

- **Workflow manifests**: declarative plans (`name/version/steps/inputs/
  capabilities_required/outputs`) validated by a dry-run coverage check that
  routes every literal step through the real monitor.
- **The workflow engine**: manifests execute as governed multi-run plans —
  `wf-<step>.<n>` intent ids, output existence checks, escalation denied.
- **Skill packages**: checksum-verified install, export/install round-trips,
  upgrades append (immutability); `package.install` is capability-gated.
- **Serving endpoints**: `POST /run` over localhost — every request becomes a
  governed run; request bodies cannot elevate.
- **The operator console**: `cli.py ps | logs | cat | projects`, and
  `grant | revoke` — capability grants are journaled events.
- **Projects**: namespaces over runs, registries, approvals, and memory;
  crossing projects requires the journaled export→install bridge.
- **Demo**: `.venv/bin/python demo/platform_demo.py`.

## Milestone 7 — the fast path

The efficiency plan's final stages land with numbers, not prose:

- **Prefix discipline**: context assembly is deterministic; the profiler's
  `prefix_share` metric shows how much of each turn a provider cache would
  already hold (the demo run: 0.72 and rising with history).
- **Turn memoization** (`src/turncache.py`): identical (model, context) →
  identical response with zero usage — journaled as `cached: true`,
  optionally persisted to the registry for cross-run reuse.
- **Model tiering** (`src/tiering.py`): a `model_policy` artifact routes
  routine steps to a small model and hard steps to the large one
  (big.LITTLE for agents); classification is pure; budgets unchanged.
- **Idempotent read-only workflows**: readonly manifests whose inputs are
  provably unchanged (fact content hashes + re-observation) replay from
  their prior run — `run.replayed`, zero new effects.
- **Quotas**: per-project token quotas enforced at submission
  (`quota.exceeded` journaled); FIFO fairness per project.
- **Benchmark + regression gate** (`cli.py cost-curve`, `src/bench.py`):
  standard tasks, naive vs optimized, a committed baseline, and a gate that
  fails on >10% cost regression.
- **Demo**: `.venv/bin/python demo/speed_demo.py` — naive 485 tokens →
  memoized 0 tokens; tiered dispatch shown; quota enforced.

## Milestone 8 — resilience and operations

The OS is boring to operate: it survives crashes, upgrades, and time.

- **Compaction** (`Ledger.compact_journal`): journals manage their own
  growth — the prefix archives as a self-verifying chain segment, its digest
  bound into a `journal.snapshot` record; the compacted journal replays.
- **Backup / restore** (`cli.py backup | restore`): hash-manifested,
  all-or-nothing restore with chain verification; derived caches excluded
  (they rebuild).
- **The chaos matrix** (`src/chaos.py`): crash at *every* seq position of a
  canonical run (deterministic prefix truncation), resume, prove semantic
  equivalence — the systematic version of the M0 kill-resume proof. Also
  proven for training: resumed runs produce byte-identical model artifacts.
- **The migration harness** (`src/migrations.py`): ordered, additive,
  idempotent journal transforms with pre-migration archiving and a sample
  `backfill-usage` migration.
- **Doctor & stats** (`cli.py doctor | stats`): every journal verified,
  approvals parsed, disk reported; read-only.
- **Demo**: `.venv/bin/python demo/resilience_demo.py` — five beats.

## Architecture in ten lines

1. One journal format: append-only, hash-chained, JSON Lines.
2. One pure monitor: `decide(intent, capabilities) → admit | deny | ask`.
3. One effect rule: nothing side-effecting happens outside an admitted,
   journaled intent.
4. Two pipes: the write pipe (M0) and the believe pipe (M5, claims → facts).
5. Runs, models, skills, workflows, facts: immutable content-addressed
   artifacts with lineage (M3).
6. The scheduler multiplexes runs with budgets and quotas (M1, M7).
7. Memory, skills, and the distiller turn runs into reusable experience (M4).
8. Workflows, packages, endpoints, projects make it a platform (M6).
9. Prefix discipline, memoization, tiering make it fast (M7).
10. Compaction, chaos tests, backups, migrations, and the doctor make it
    boring to operate (M8).

## Milestone 51 — the edge profile

The OS meets the edge, as protocol (SPEC v3, additive; ADR-0009):

- **Fencing**: non-idempotent effects (actuators, self-updates) commit a
  durable `effect.commit` BEFORE execution; a resume that finds a commit
  without a receipt SUPERSEDES — the pyro bolt fires once or never, never
  twice. Exhaustively model-checked (`fencing.modelcheck`), then exercised
  by `powercut.powercut_resume_trials`: a real run is cut while the
  actuator is firing and resumed at every byte offset of what was durable,
  with the actuator's fires counted across the cut (2,596 offsets; the
  test fails if any resume fires a committed effect a second time, leaves
  committed work un-superseded, or executes uncommitted work twice).
- **Group commit**: `durability="window"` batches fsyncs behind a
  durability window W; `sync=True`/`flush()` are the boundaries. Measured:
  ~75× cheaper appends than fsync-per-record on the dev host.
- **Attenuation, not expiry**: delegated grants bounded by journal-derived
  effects/tokens — a partitioned node has no trusted clock; it always has
  its ledger.
- **The degradation ladder**: normal → partitioned → brownout → recovery;
  each mode suspends intent kinds by name, every transition journaled.
- **Typed devices**: schema-validated command envelopes, reversibility
  declared, irreversible commands denied and routed to the human;
  sensor readings are claims (plausibility + cross-sensor verification).
- **Egress**: `allow_domains` compiled to a default-deny ACL enforced at
  the socket boundary — reachability matches the grant.
- **Self-update as an effect**: gated, fenced, A/B slot with verbatim
  rollback.
- **Portability**: the kernel runs on win32 for the first time (three
  kernel finds fixed on the way); `python demo/edge_demo.py` is
  host-agnostic evidence.

## H-series — the metal line (Day 0–15): a witnessed first boot

A second implementation of the frozen SPEC grew on this repo in fifteen
witnessed days, developed and proven on a Windows 11 Home 26H2 rig with
QEMU (TCG) as the reference machine — **no firmware, no bootloader**
(ADR-0010/0011's boot protocol, made flesh):

- **Day 0** — a 7 KB ELF32 Rust image boots by QEMU direct kernel load;
  the 16550 serial line is the witness console.
- **Day 1** — hand-rolled SHA-256 (the hash IS the TCB; zero
  dependencies), FIPS-pinned at every boot; the kernel measures its own
  loaded footprint.
- **Day 2** — genesis on metal; `tools/metal_verify.py` feeds
  metal-written records to the frozen Python `verify_chain`. PASS — and
  it caught a real unsorted-nested-key bug on its first run.
- **Days 5–7** — the monitor on metal: pure, total, no-alloc `decide()`;
  intents arrive over a TCP serial line (the untrusted proposer lives
  outside the TCB); the four-record protocol journals live, denials on
  the record with reason strings byte-identical to Python (asserted).
- **Days 8–10** — the power-cut drill: QEMU killed hard while the kernel
  handles a command; the surviving journal is fed back as PREFIX records
  and re-verified on metal with its own sha256; the run resumes and
  finishes — fed+new form ONE chain under the Python contract. A flipped
  byte in a fed record: REFUSED, halt. `--sweep` repeats this at every
  Nth byte offset of the cut boot's console.
- **Days 11–12** — **the byte-diff oracle**: the same canned scenario
  through both kernels produces **byte-identical journals**. Two
  implementations, one contract. The oracle also anchors the metal's
  decisions to the real agent loop (below).
- **Day 13** — the witness renderer: captured runs re-narrated for
  spectators (`metal/tools/witness.py`).
- **Day 14** — CI: ubuntu runs the full suite + the metal build; windows
  runs the full suite + the metal build; the QEMU oracle and drill run
  in a job that is allowed to fail while the tracked QEMU-8.2 item is
  open. Screenshots of every day: `docs/screenshots/day*.png`.
- **Day 15** — the live-agent line: a real model (glm-5.3 via the
  coding-plan API) drove both kernels through the same seam — the Python
  kernel completed an autonomous run and the metal kernel drove the
  bare-metal image over the serial line, including the power-cut beat.
  Evidence: `docs/screenshots/day15-*.png` (see the post-review note
  below for the defect found in `metal/live-metal-session.log`).
- **After the code review** — what the committed logs did and did not
  show. `metal/day57-drive.log` and `metal/live-agent-rehearsal.log` hold
  up: byte-canonical, chaining, and every decision is the real loop's
  (checked by the test-suite against the committed logs). The live
  session's log, `metal/live-metal-session.log`, does not: its final
  record is not JSON, because the kernel's string writer stopped at the
  first character outside ASCII — and the console above it says "chain
  verified on metal". The kernel now writes every UTF-8 string as Python
  does and refuses (instead of panicking) a record that does not fit, and
  `tools/host_contract.py` checks its own `journal.rs` and `monitor.rs`
  against Python with **stable** cargo — no nightly, no QEMU:

  ```
  $ python tools/host_contract.py
  HOST CONTRACT: PASS — 28 records and 32 paths agree with Python (10 over-long records refused, none truncated)
  ```

  Run against the kernel as it was, the same check ends in the kernel's
  panic (`range end index 1025 out of range for slice of length 1024`).
  The oracle and the drill have **not** been re-run on the rig since the
  kernel was changed — the image needs nightly Rust with `build-std`,
  which the reviewing machine did not have.

Re-scope, recorded honestly: the dev rig's journal persistence is the
serial line itself (host-captured); the virtio-blk driver remains on
the G2 ladder — nothing in the protocol depends on it, and the
power-cut drills cut the real durable medium.

## Roadmap (as drawn at M0 — everything on it has since shipped)

![Roadmap](docs/roadmap.svg)

This was the original M0-era plan; every item on it is implemented today —
**v0.2** (real model, tools, pass-by-reference), **v0.3** (fan-out, budgets,
profiler), **v0.4** (the believe pipe), **v0.5** (model subsystem) — plus
some forty further milestones through M51 (the sections above), the
H-series metal line, and Day 15's live-model sessions.

**Designed but not yet built** — the honest gap list:

- **Milestone 52, the readiness probe** (`GET /v1/ready` running the doctor,
  503-with-findings when unfit): fully specified as a prompt chain in
  `prompts/m52/`, with no implementation in `src/` yet. The release it would
  tag (v2026.10.5.13) does not exist.
- **The hypervisor plane** (`docs/adr/ADR-0010-the-hypervisor-plane.md`):
  a designed delivery sequence — pinned node image, WASM effector class,
  harness-as-PID-1 node VM, micro-VM spike, host-mediated fenced effects —
  none of which exists in the tree yet.
- **The virtio-blk driver** on the metal side (the "G2 ladder"): the dev rig's
  journal persistence is the serial line, and nothing in the protocol depends
  on a block device yet.

## Privacy & network

By default everything runs offline: the default model is `CannedModel`
(deterministic, no network), and `fetch_url` is denied unless the run's
capabilities grant the domain (`allow_domains`, default-deny). Network egress
happens in exactly two cases, both operator-configured: a real model behind
the seam (`--model real` with `HARNESSOS_MODEL_BASE_URL` /
`HARNESSOS_MODEL_API_KEY` / `HARNESSOS_MODEL_NAME` — your prompt and context
text go to that endpoint), and explicitly granted `fetch_url` domains, whose
responses are journaled as claims and verified before they reach the model.
There is no telemetry.

## Design principles

1. **The kernel is a protocol, not a program** — the trusted base is one pure function and one journal.
2. **Everything is journaled** — replay, audit, resume, and determinism all fall out of one decision.
3. **Capabilities, not ambient authority** — an agent can do only what its grant says, and refusals are first-class records.
4. **Effects need a receipt** — nothing side-effecting happens outside the journal.

---

Copyright © 2026 Dan Park.
Released under the [Apache License 2.0](LICENSE).
Made with ❤️ in California.
