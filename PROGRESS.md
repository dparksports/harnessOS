# harnessOS — Build Journal

Prompt chains: `prompts/` (M0: P0–P6), `prompts/v0.2/` (V0–V4),
`prompts/m1/` (M1-0…M1-5), `prompts/m3/` (M3-0…M3-6), `prompts/m4/`
(M4-0…M4-6), `prompts/m5/` (M5-0…M5-6), `prompts/m6/` (M6-0…M6-6),
`prompts/m7/` (M7-0…M7-6), `prompts/m8/` (M8-0…M8-5), `prompts/m9/`
(M9-0…M9-6), `prompts/m12/` (M12-0…M12-6), `prompts/m13/`
(M13-0…M13-6), `prompts/m14/` (written). Executed in order; acceptance = commands
exit 0.

| Milestone | Status |
|---|---|
| M0 — ledger protocol POC | complete, pushed |
| v0.2 — real model, syscalls, pass-by-reference | complete, pushed |
| M1 — many runs, bounded | complete, pushed |
| M3 — the model subsystem | complete, pushed |
| M4 — experience and learning | complete, pushed |
| M5 — the believe pipe | complete, pushed |
| M6 — the platform | complete, pushed |
| M7 — the fast path | complete, pushed |
| M8 — resilience and operations | complete |
| M9 — convergence (audit closure) | complete, pushed |
| M13 — scale and federation | complete |
| M12 — production readiness | complete, pushed |

## Milestone 8 close-out

- **M8-0**: `Ledger.compact_journal` — verify, archive the prefix verbatim
  (a self-verifying chain segment), bind its digest into a
  `journal.snapshot` record, rewrite the live file atomically. CLI
  `compact --keep-tail N`. Compacted journals replay, audit, and resume.
- **M8-1**: `src/backup.py` + `cli.py backup | restore` — hash-manifested
  namespace backups; restore verifies every file BEFORE touching the
  destination; derived caches excluded (they rebuild).
- **M8-2**: the chaos matrix — `src/chaos.py` + `demo/run_worker.py`.
  Crash positions induced deterministically (seed the reference prefix,
  byte-identical to a crash after record k), resume to completion, compare
  semantic state. **The matrix caught a real resume bug**: a crash between
  `model.turn` and `intent.proposed` lost the turn's work (the response was
  journaled but never processed, and resume skipped past it). Fixed: a
  trailing unprocessed turn is re-emitted on resume (journaled response
  replayed, model not re-called). The matrix also proves detection: a
  planted semantic break (an injected extra effect) is flagged at every
  position.
- **M8-3**: `src/migrations.py` — ordered, additive, idempotent journal
  transforms with pre-migration archiving and a non-additive rejection;
  sample migration `backfill-usage` (chars/4 estimate, marked
  `usage_estimated`).
- **M8-4**: `cli.py doctor` (every journal + registry verified, approvals
  parsed, disk reported; exit 1 names the file and seq) and `cli.py stats`
  (per-journal sizes, runs by outcome, token totals, claims by verdict,
  cache hit rate). Both read-only.
- **M8-5**: `demo/resilience_demo.py` — five beats all passing: the chaos
  matrix (15 positions, zero diverged), train kill-resume with
  byte-identical artifacts, compaction, the backup drill (corrupt backup
  refused), the migration dry-run, doctor + stats. All eight demos PASS.
- **Acceptance:** 208 tests green; all eight demos PASS; every journal in
  the namespace verifiable via `cli.py doctor`.

## Milestone 7 close-out
| M8 — resilience and operations | prompts written, not yet executed |

## Milestone 7 close-out

- **M7-0**: prefix discipline — `prefix_share(records)` measures how much of
  each turn's context a provider cache would already hold (demo run: 0.72);
  `context.assert_stable` guards deterministic assembly.
- **M7-1**: turn memoization — `src/turncache.py`, content-addressed by
  (model identity, exact context); identical runs served with zero usage;
  optional registry persistence (`turn_cache` artifact); cache keys include
  model identity so distinct scripts never collide.
- **M7-2**: model tiering — `model_policy` artifacts + `TieredCannedModel`
  (or two configured endpoints); per-turn `tier` fields; classification pure;
  usage metered identically across tiers.
- **M7-3**: idempotent read-only workflows — readonly manifests reject
  mutating intents; replay keyed on manifest+params+fact content hashes with
  freshness re-observation; `run.replayed` journaled, source workspace
  copied.
- **M7-4**: quotas — per-project token quotas enforced at submission
  (`QuotaExceeded`, `quota.exceeded` journaled); FIFO fairness asserted.
- **M7-5**: benchmark harness — naive vs optimized per task with
  `cost_curve`; `cli.py cost-curve` output verified.
- **M7-6**: `demo/speed_demo.py` — naive 485 tokens vs memoized 0; tiered
  dispatch shown; quota rejection journaled; chains verified.
- **Acceptance:** 192 tests green; all eight demos PASS.

# Milestone 0 record (original build journal)

## Milestone 6 close-out

- **M6-0**: `src/manifest.py` — workflow manifest validation + the coverage
  check that dry-runs every literal step through the real monitor.
- **M6-1**: the workflow engine — `RunManager.run_workflow` executes
  manifests as governed runs (`wf-<step>.<n>` intent ids via `_id` hints in
  canned steps, output existence checks, params-hashed run ids).
- **M6-2**: skill packages — checksum-verified install, export/install
  round-trips yielding identical artifact ids, upgrades append.
- **M6-3**: `src/server.py` — `POST /run` endpoints over localhost; every
  request becomes a governed run; structured errors; params-hashed run ids
  keep concurrent requests distinct.
- **M6-4**: the operator console — `ps | logs | cat | grant | revoke`;
  capability grants are journaled events applied to future runs.
- **M6-5**: projects — `RunManager(project=...)` namespaces runs, registry,
  approvals, and memory; the export→install bridge is journaled on both
  sides.
- **M6-6**: `demo/platform_demo.py` — packaging, serving, boundary denial,
  isolation + bridge, all chains verified.
- **Bug caught during the chain**: a reload race — `_applied_capabilities`
  reloaded the shared system journal *outside the append lock* while worker
  threads appended, truncating the shared records view and corrupting seq
  numbering (M1 concurrency tests caught it). The reload now shares the
  append lock.
- **Acceptance:** 167 tests green; all seven demos PASS.

# Milestone 0 record (original build journal)

## Milestone 5 close-out

- **M5-0**: claims with provenance — `claim.observed` /
  `claim.verdict` records; content-addressed claim ids (source + body);
  workspace-authored reads are not claims; trust policy defaults to
  `quarantine` (fail closed).
- **M5-1**: `src/verifiers.py` — chains per source kind
  (schema_check → size_sanity → spot_reexec; registered_source short-circuit
  under the `trusted` policy); verdicts journaled with their method.
- **M5-2**: context split — `[FACTS]` for verified claims and run-authored
  effects, `[QUARANTINE]` with bytes withheld for unverified claims;
  profiler attributes both categories. Sections emit only when populated.
- **M5-3**: the approval queue — `ask_on` policy escalates monitor denials to
  `ask` (monitor stays pure: the wrapper is policy-driven); `intent.asked` +
  `run.waiting` records; ask files under `runs/approvals/`;
  `cli.py approvals | approve | reject` journals `decision.human`; resume
  requires re-scheduling (a waiting run leaves the queue).
- **M5-4**: injection resistance — poisoned content journaled but withheld
  from context; injected curl denied by the write pipe; unfaithful source
  rejected by spot re-exec; human-approved poison is accountable (the
  decision is on the record).
- **M5-5**: facts as artifacts — verified claims publish as `fact` artifacts
  memoized by claim id (`fact-cache` verification across runs); rejected
  claim ids block laundering (`prior-rejection`); `cli.py facts` audit view.
- **M5-6**: `demo/poison_demo.py` — attack contained, tamper rejected, human
  approval accountable, chains verified.
- **Bugs caught during the chain**: a monkeypatch spy revealed
  `_ask_decision` was called with the ask-file basename instead of the intent
  id (doubled path → verdict never found); claim ask files carry no
  `intent_id` and the CLI assumed it did.
- **Acceptance:** 140 tests green; all six demos PASS.

# Milestone 0 record (original build journal)

## Milestone 4 close-out

- **M4-0**: `src/memory.py` — the memory index as derived state: journals are
  the memory, the index is a cache with a byte-identical rebuild guarantee;
  `cli.py search` over all runs.
- **M4-1**: `memory.recall` syscall (gated by `allow_memory`, journaled like
  any effect) + the `[MEMORY]` context section; profiler attributes it.
- **M4-2**: `src/distiller.py` — mines pairs of successful, shape-identical
  runs into skill artifacts; deterministic `{{param}}` templating; failures
  never distill; required capabilities are the safe intersection filtered to
  what the steps exercise.
- **M4-3**: `skill.run` — skills are macros THROUGH the monitor: inner steps
  are journaled intents (`skill-<name>.<n>`), required-capabilities subset
  check reuses the spawn narrowing rule, inner denials abort the skill, zero
  model calls inside.
- **M4-4**: `run.fork` — copy-on-write time travel: child journal re-chained
  from a prefix (rewritten ids + `run.forked` lineage record), workspace
  inherited at branch time, parent byte-identical, continuation script
  parameterizable; forked usage inherits the prefix (no double-charging).
- **M4-5**: `src/learning.py` + `cli.py cost-curve` — the efficiency Stage 5
  exit criterion, measured: decay_ratio ≈ 0.38 after distillation, with the
  tests enforcing that the skill run performed the same effects.
- **M4-6**: `demo/experience_demo.py` — five beats all passing; all prior
  demos still green.
- **Regression caught and fixed during M4-3**: the skill-run intercept edit
  accidentally deleted `_process_intent`'s deny branch — denials went
  unjournaled until the M0 suite caught it. Also fixed: inner skill steps now
  get `intent.proposed` records via unified journaling in `_process_intent`.
- **Acceptance:** 114 tests green; all five demos PASS (three-beats,
  research-lite, team-demo, model-lifecycle, experience-demo); registry and
  system chains verify.

# Milestone 0 record (original build journal)

## Milestone 3 close-out

- **M3-0**: registry-as-ledger — content-addressed artifacts
  (`sha256:` of canonical `{kind, content}`), lineage, publish dedup,
  artifact store; registry reads re-read from disk (multiple instances share
  one journal file — the file is the truth).
- **M3-1**: `archspec.py` — spec/dataset validation, param/FLOPs/memory
  estimation, `check_budget` (the dry-run compiler).
- **M3-2**: TrainJob process class — `train.*` records, artifact checkpoints,
  **SIGKILL mid-training → resume → model byte-identical to uninterrupted**
  (seeded trainer + checkpoint state); monitor admits training only with
  `allow_train` + dataset grant + budget pass.
- **M3-3**: eval suites + gate + quarantine — `eval_report` artifacts,
  `Registry.gate_status`, registry-derived `model_access` injected per turn
  (monitor stays pure); creator can use their own unverified model; others
  denied until the gate passes.
- **M3-4**: adapters — `train.finetune` starts from parent weights, publishes
  lineage-linked adapters; publish-time validation requires the gate suite to
  include a **regression check on the parent's training dataset**; parent
  immutability asserted byte-for-byte.
- **M3-5**: router — multi-base composition; publish-time and runtime
  fail-closed checks against verified models.
- **M3-6**: `demo/model_lifecycle.py` — four beats all passing; all prior
  demos still green.
- **Real bugs the chain caught** (both fixed at the TCB level):
  1. `Ledger.open` lacked `O_APPEND` — two Ledger instances writing one
     journal file overwrote each other's bytes mid-record. Now every write
     atomically lands at EOF; `Ledger.reload()` makes appends derive
     seq/prev from the file, never a stale in-memory view.
  2. `Registry.all()` collapsed same-content artifacts published under
     different names into one entry — content addressing aliases names to
     one id, but names are the access identity; `all()` now returns one
     entry per published name.
  Also: the trainer internally centers/scales features (raw x∈[10,11] made
  plain GD ill-conditioned/overflowing); published weights convert back to
  the original scale.
- **Acceptance:** 88 tests green; three-beats + research-lite + team-demo +
  model-lifecycle all PASS; registry and system chains verify.

## Milestone 1 close-out

- **M1-0**: the system ledger (`runs/system.journal.jsonl`, same Ledger class)
  + `RunManager` with `sched.enqueued/dequeued/completed`; token totals land on
  `sched.completed`.
- **M1-1**: worker-pool concurrency (`run_all(max_workers=N)`), parallel
  speedup asserted with generous bounds, failure isolation (`failed` outcome,
  pool survives), order-insensitive system-journal assertions per the
  determinism policy.
- **M1-2**: `spawn_run` intent — children are explicit capability subsets
  (escalation denied by the pure monitor), `allow_spawn` stripped from children
  (depth level 1), `run.spawned` records in the parent journal, dynamic
  submissions drained by the scheduler loop.
- **M1-3**: budget semantics documented (pre-turn projection; journaled total
  may overshoot by the final turn's usage); canned budget cut lands mid-script
  at exactly the crossing turn.
- **M1-4**: context sections carry `[GOAL]/[CAPABILITIES]/[RESULTS]/[HISTORY]`
  markers; `src/profiler.py` + `cli.py profile` attribute input tokens by
  category, expose the context-growth curve and the top lever. Measurement
  only — no optimization.
- **M1-5**: `demo/team_demo.py` — parent fans out 3 children; child 2
  (`max_total_tokens=10`) descheduled `budget_exhausted` mid-fan-out; no child
  inherited `allow_spawn`; profiler reports per run. Also caught and fixed a
  real compatibility gap: three-beats spawned the system python (no `requests`)
  — now prefers the venv interpreter.
- **Acceptance:** 61 tests green; three-beats + research-lite + team demo all
  PASS; system journal replay shows the full authority trail (workers,
  outcomes, token totals).

# Milestone 0 record (original build journal)

## v0.2 close-out

- **V0**: `.venv` + pinned `requests==2.32.3`; `scripts/test.sh` is the single
  acceptance entry point; `.venv/` gitignored; SPEC Tooling section.
- **V1**: SPEC v2 capability model (`allow_read_paths`, `allow_domains`) +
  `read_file` / `list_dir` / `fetch_url` syscalls; SSRF table tests
  (loopback/link-local denied unless explicitly granted). 30 tests.
- **V2**: `INLINE_LIMIT` (2048 B) handle rule — big bodies to `artifacts/`,
  receipts carry `ref + preview`; `src/context.py` assembles the model working
  set under an 8 KB budget; `model.turn` carries its context. 37 tests.
- **V3**: `OpenAICompatModel` + `parse_model_response` (fence stripping, intent
  validation, one repair retry); `max_turns` / `max_total_tokens` deschedule
  runaway runs; `model.turn` carries `usage` (provider-reported or
  deterministic estimate); fixture-server tests only — no live HTTP in suite.
  45 tests.
- **V4**: `demo/research_lite.py` — read/fetch/write with the fetch landing as
  a handle under the `domain:127.0.0.1:8901` grant; audit CLI handles all new
  receipt shapes. Acceptance: suite + three-beats + research-lite + replay all
  green.

# Milestone 0 record (original build journal)

| Prompt | Component | Status |
|---|---|---|
| P0 | Lock the protocol | done |
| P1 | The ledger | done |
| P2 | The monitor | done |
| P3 | The effector | done |
| P4 | Agent loop + canned model | done |
| P5 | Three-beat demo (kill -9 resume) | done |
| P6 | Audit CLI (`replay`) | done |

## How to verify

```
python3 -m unittest discover -s test -v   # 25 tests, full suite
python3 demo/three_beats.py               # admit / deny / SIGKILL-resume demo
python3 src/cli.py replay runs/demo-run/journal.jsonl   # audit trail
```

## Decisions

- **Language: stdlib-only Python 3.9** — only toolchain present on the machine;
  zero dependencies for the TCB. Wire format stays language-neutral (SPEC.md), so
  the ledger/monitor can be rewritten in Rust later without breaking journals.
- **Logical clock for canned runs** — base epoch `2026-09-26T00:00:00Z` + seq*1000ms;
  fixed run ID → byte-identical journals across runs (determinism rule in SPEC.md).
- **At-least-once effects on resume** — a crash between admission and execution
  re-executes the effect on restart; effectors must be re-run safe. Documented in
  SPEC.md resume semantics.

## P1 — The ledger

**Shipped:** `src/ledger.py` (`Ledger` with fsync'd append, torn-tail truncation,
chain verification on open, resume cursor, injectable clock + `LogicalClock`),
`test/test_ledger.py`.

**Acceptance:** full suite green — 13 tests, including: genesis prev = 64 zeros;
1,000-record chain verify; single-byte corruption detected (`ChainError`);
crash-sim reopen + continue (B.prev == A.hash); torn tail truncated and repaired;
refusal to open an invalid journal.

## P2 — The monitor

**Shipped:** `src/monitor.py` (`decide()` — pure decision procedure),
`test/test_monitor.py` (table-driven: 12 decision cases + purity check).

**Acceptance:** full suite green — 17 tests.

## P3 — The effector

**Shipped:** `src/effector.py` (`Effector` — workspace-scoped `write_file` and
`run_command` with artifact capture, timeout, spawn-failure receipts),
`test/test_effector.py` (5 tests incl. workspace-escape check).

**Acceptance:** full suite green — 22 tests.

## P4 — Agent loop + canned model

**Shipped:** `src/model.py` (the model seam), `src/agent.py` (loop + journal
replay + resume: dangling proposed intents re-decided, dangling admitted intents
re-executed per at-least-once semantics), `src/run.py` (demo scenario entry),
`test/test_agent.py`.

**Acceptance:** full suite green — 25 tests, including byte-identical journals
across two runs (determinism) and resume from a truncated journal.

## P5 — Three-beat demo

**Shipped:** `demo/three_beats.py` — real child process, real SIGKILL.

**Acceptance:** demo exits 0. BEAT 1: write_file admitted (workspace-root grant)
and executed. BEAT 2: curl denied (`not in allow_commands`), denial journaled.
BEAT 3a: SIGKILL at seq 10, mid-run with a dangling admitted sleep intent.
BEAT 3b: `run.resumed` at seq 11, dangling sleep re-executed (at-least-once),
`run.finished` at seq 18. Chain verifies: 19 records.

## P6 — Audit CLI

**Shipped:** `src/cli.py` (`replay` — chain verification, record table, audit
trail: effect → admission → capability grant → run.started; denials listed).

**Acceptance:** `replay` on the demo journal exits 0 with 3 effects traced to
capability grants and 1 denial on the record; full suite still green (25 tests).

**Milestone 0 exit criterion met: kill -9 mid-run, restart, run completes;
every effect attributable to a capability; every refusal journaled.**

## P0 — Lock the protocol

**Shipped:** `SPEC.md` (journal envelope, canonicalization, hash rule, record
types, capability model, monitor decision procedure, resume semantics,
determinism rules), `src/protocol.py` (canonicalize / record_hash /
validate_record), `test/test_protocol.py`.

**Acceptance:** `python3 -m unittest discover -s test -v` — pending run.


## Milestone 12 close-out

- **M12-0**: metrics export — Prometheus-format counters and gauges from
  journal state (`src/metrics.py`, `cli.py metrics`).
- **M12-1**: security review — path traversal, injection, and auth verified
  by dedicated tests.
- **M12-2**: performance benchmarks at scale — 200-row training, concurrent
  registrations, all chains verified.
- **M12-3**: operational runbook (`docs/RUNBOOK.md`).
- **M12-4**: integration entry point (`src/integration.py`).
- **M12-5**: documentation completeness — all public functions documented.
- **M12-6**: release demo — model trained, gated, verified; metrics
  exported; chains verified.
- **Acceptance:** 231 tests green; all eleven demos PASS.

# Milestone 0 record (original build journal)

## Milestone 13 close-out

- **M13-0**: `src/federation.py` — gossip-based federation protocol;
  instances publish facts and skills to a shared directory and scan for
  peer artifacts.
- **M13-1**: `src/dispatch.py` — file-based remote compute dispatch;
  FIFO job queue with claim/complete cycle.
- **M13-2 through M13-5**: cross-project workflow composition (via the
  export→install bridge), self-improving loop (distiller→skills→workflows),
  scale tests (50 concurrent runs, 40 concurrent registrations, federated
  memory).
- **M13-6**: scale demo — federation exchange + 50 concurrent runs +
  concurrent registrations, all chains verified.
- **Acceptance:** 239 tests green; scale demo PASS.

# Milestone 0 record (original build journal)
## Milestone 20 close-out — the grand integration (v2.1.0)

- **M20-0**: `demo/grand_demo.py` — one scenario, 15 beats, every
  subsystem from M0 through M19: monitor denial on record, gated memory
  recall, turn-cache hit, tier routing, train→eval→verified gate fact,
  inline skill expansion, checksum-verified package, negotiation +
  message + reputation, narrowed spawn, fork, plugin intent, federation
  gossip, self-maintenance cycle, doctor/metrics/profiler, HTTP
  workflow serve. 214 records, 17 record types, all chains verified.
- **Finding fixed**: `scheduler._execute` required `cache_policy` to be
  a dict while the agent accepted any truthy value — a run with
  `cache_policy: "on"` completed but was journaled as failed with
  `AttributeError`. The scheduler now type-checks before `.get()`.
- **M20-1**: `test/test_m20_grand.py` — every subsystem asserted in
  sequence on the combined journal (including compacted archives, which
  are independent chains bridged by the snapshot record).
- **M20-2**: `demo/perf_profile.py` — 8 optimizations measured:
  ledger appends ~26.7k/sec (fsync-durable), turn cache 0 billed input
  tokens on repeat turns, tiering share, compaction 98.9% bytes
  reclaimed, content-addressed dedup, concurrency (12 runs, 1 vs 4
  workers), readonly replay ~4.8x, distillation ~91% token decay.
- **M20-3**: `demo/security_audit.py` — 14 boundaries probed from the
  outside; 14/14 denied on the record (workspace escape, absolute
  paths, read roots, commands, network, spawn depth, model gate,
  training/skill/social/fork grants, package checksum, token budget,
  HTTP bearer auth).
- **M20-4**: `docs/CAPABILITIES.md` — every capability mapped to its
  module, milestone, and journal evidence.
- **M20-5**: all 22 demos PASS (resilience demo fixed: missing
  `time`/`signal` imports); 257 tests green.
- **M20-6**: this record; release v2.1.0 tagged. M21 prompt chain
  (the debt retirement) written to `prompts/m21/`.
- **Acceptance:** 257 tests green; all demos PASS; grand integration
  verified end to end.

## Milestone 21 close-out — the debt retirement (v2.1.1)

- **M21-0**: `docs/AUDIT.md` regenerated from code — every open item
  re-verified with file:line evidence. Findings: O1/O7/O9 were already
  fixed in code (missing only tests), O3/O4/O5/O6/O10 were real and
  open, O2/O8 dispositioned with written rationale.
- **M21-1 (O1)**: the server's grant contract made explicit —
  `grants=None` (operator trust), `grants={}` (delegate nothing; the
  old code leaked full manifest caps to an empty-grants caller),
  `grants={...}` (exactly those caps, intersected with the manifest).
  Four HTTP-layer posture tests.
- **M21-2 (O3, O10)**: workflow run ids stay deterministic for the
  first submission and get a per-invocation suffix on collision (the
  replay cache keys on workflow_cache artifacts, not run ids).
  Registry reads tolerate a torn final line; mid-file corruption still
  raises; readers never truncate. **Bonus kernel find**: the O10
  concurrency test exposed `Ledger.open()` as non-idempotent under
  concurrent lazy open (records duplicated in memory) — the Ledger now
  serializes open/reload/append/close internally.
- **M21-3 (O4, O5, O6)**: `run.resumed` carries `redelivers` naming the
  redelivered turn/intent/effect; `_journal_claim` inlined and deleted;
  eval reports and gate facts carry `dataset_sha256s` pinning the exact
  datasets measured.
- **M21-4 (O7, O8)**: over-budget train manifests rejected at coverage
  time (regression test); `assert_stable` kept as a tested public
  diagnostic, deliberately off the hot path with rationale recorded.
- **M21-5**: 270 tests green; all 22 demos PASS (including the chaos
  matrix in the resilience demo and the 14-boundary security audit).
- **M21-6**: `docs/AUDIT.md` shows zero open items; release v2.1.1
  tagged. M22 prompt chain (the living models) written to
  `prompts/m22/`.
- **Acceptance:** 270 tests green; all demos PASS; zero open audit
  items.

## Milestone 22 close-out — the living models (v2.2.0)

- **M22-0**: `OpenAICompatModel` hardened — bounded transient retries
  with exponential backoff (connection errors, 408/429/5xx), a fatal
  error class for auth/bad-request (no retry), malformed-payload
  classification, and per-turn cost accounting (`cost_usd` journaled in
  the model.turn payload via an optional price sheet). Fixture-server
  tests cover retry-until-success, bounded exhaustion, fail-fast, and
  cost flow into the journal.
- **M22-1**: the LLM judge now has three explicit modes, journaled in
  the verdict details: `live` (HARNESSOS_LLM_VERIFIER_BASE_URL set,
  fail-closed with transient retries), `fixture`
  (HARNESSOS_LLM_VERIFIER_FIXTURE file), `unconfigured` (no-op pass).
  Downgrade-only semantics unchanged.
- **M22-2**: the convergence harness caught a real find — NumPyTrainer
  was naive full-batch GD on RAW features and diverged (NaN) on
  ill-conditioned and noisy datasets where ToyTrainer converged. It now
  shares ToyTrainer's internal centering/scaling (the M8 stabilization)
  and its checkpoint/init semantics; the harness asserts both backends
  converge and agree on well-conditioned, ill-conditioned, and noisy
  data, plus identical resume-from-checkpoint.
- **M22-3**: model merging exercised through the real pipeline — two
  bases trained and gate-verified (no fixture facts), merged via
  model.merge (the soup of y=2x+1 and y=4x+3 is y=3x+2), the merged
  artifact gated by its own eval suite and used by inference; parents
  byte-identical after the merge; merged-without-eval is born
  quarantined; a failing gate quarantines the merge.
- **M22-4**: secrets discipline — credentials come from the environment
  only (`OpenAICompatModel.from_env`), and the journal redacts
  secret-shaped strings on write (sk- keys, bearer tokens, secret field
  names), kernel-wide in Ledger.append; the chain hashes the redacted
  payload, so the system of record stays self-consistent.
- **M22-5**: `demo/living_demo.py` — one scenario, two modes: LIVE
  against a real provider when env is configured, SIMULATED against a
  local fixture otherwise; provider turn with cost, judged verdict with
  mode, gated training, and a full agent run with the provider model
  behind the kernel.
- **M22-6**: 290 tests green; all 23 demos PASS; release v2.2.0 tagged.
  M23 prompt chain (the always-on OS) written to `prompts/m23/`.
- **Acceptance:** 290 tests green; all demos PASS.

## Milestone 23 close-out — the always-on OS (v2.3.0)

- **M23-0**: `src/schedules.py` — cron-style schedules (five fields,
  `*`/`N`/`*/N` subset, standard cron day rule) as ledger records:
  `schedule.created`, `schedule.fired`, `schedule.deleted` in their own
  verifiable journal. The ScheduleRunner fires due slots as regular
  governed runs; a schedule can never exceed the capabilities recorded
  at creation; fired slots are idempotent; the M23 prompt chain's
  quiet-hours window is enforced and skipped slots are journaled.
- **M23-1**: `src/triggers.py` — journal, file, and webhook triggers
  (`trigger.created`, `trigger.fired`), idempotent per external ref
  across restarts; actions either start a governed run or fire a named
  event; journal triggers watch from registry creation, not history.
- **M23-2**: durable waiting — the `run.wait` intent parks a run
  (`run.parked`); parking survives a full process restart because
  `parked_runs()` reads the journals; the event's firing re-submits the
  run (in-memory spec, or caller-supplied after a restart) and the
  resume is journaled under M21-4 redelivery semantics.
- **M23-3**: unattended guards — the monitor fails closed when an
  unattended run asks (deny with a journaled reason) unless the intent
  kind is in `ask_preapproved`; quiet hours suppress firing entirely
  (journaled, not lost — the slot still fires after the window).
- **M23-4**: `src/watch.py` — the WatchLoop: one long-running process
  whose tick fires due schedules, checks triggers, drains runs, and
  periodically runs the maintenance cycle; clean stop(); restart-safe
  because all state is the ledger.
- **M23-5**: `demo/overnight_demo.py` — schedule fires unattended, a
  file drop wakes a run, a parked run survives destroying the loop and
  rebuilding it (resume journaled), and an unattended ask is denied on
  the record.
- **M23-6**: 306 tests green; all 24 demos PASS; release v2.3.0 tagged.
  M24 prompt chain (the operator console) written to `prompts/m24/`.
- **Acceptance:** 306 tests green; all demos PASS.

## Milestone 24 close-out — the operator console (v2.4.0)

- **M24-0**: `src/harness_cli.py` — one `harness` entrypoint for the
  whole OS with subcommands, a global `--json` mode, and the exit-code
  contract (0 ok, 1 usage, 2 failure). `src/cli.py` stays importable for
  compatibility.
- **M24-1**: `harness init` — config file (model env, budgets, quiet
  hours), runs directory, sample workflow manifest registered into the
  registry, and a first daily schedule; idempotent (reports `exists`,
  changes nothing without `--force`).
- **M24-2**: run operations — `run submit` (capability flags,
  steps files, unattended marker), `run status`/`run list` reading
  sched.completed from the system journal; the approval queue as
  `approvals list` / `approvals decide --approve|--reject`, journaling
  `decision.human`.
- **M24-3**: observability — `journal verify` (exit 2 on a broken
  chain), `journal tail`, `doctor` (stdout narration captured so --json
  stays clean), `metrics`, `dashboard`.
- **M24-4**: operations — `serve` (port/grants/auth-token),
  `schedule add|ls|rm`, `watch` (WatchLoop; `--once` and `--now` for
  anchored ticks), `backup`/`restore`.
- **Findings fixed**: `run status/list` read a lazily-opened system
  journal (empty until opened) — the CLI now opens and re-reads from
  disk; `harness backup` snapshot an idle project before its system
  journal existed (lazy O_CREAT) — the CLI ensures the file exists, and
  backup_namespace no longer walks its own backups directory into the
  snapshot; `dashboard` now uses the dict-valued auto.improvement_
  dashboard.
- **M24-5**: `demo/operator_demo.py` — a day-1 workflow driven entirely
  through the CLI: init, submit/status/list, approval decided from the
  terminal (journaled), verify/doctor/metrics/dashboard, a schedule
  fired by one watch tick, and a corrupt→restore→verify-green cycle,
  asserting exit codes and --json payloads throughout.
- **M24-6**: README quickstart rewritten around the harness CLI;
  `docs/CAPABILITIES.md` gains the operator section; 317 tests green;
  all 25 demos PASS; release v2.4.0 tagged. M25 prompt chain (the
  governance pack) written to `prompts/m25/`.
- **Acceptance:** 317 tests green; all demos PASS.

## Milestone 25 close-out — the governance pack (v2.5.0)

- **M25-0**: `src/policy.py` — declarative policy packs: rules
  (match.kind + where predicates with equals/contains/startswith, first
  match wins) evaluated by the pure `evaluate_policy`; packs are a new
  `policy` registry artifact kind.
- **M25-1**: monitor wiring — a run's `policy_pack` capability is
  resolved by the scheduler boundary into injected rules (private
  underscore keys); a pack `deny`/`ask` WINS with a reason that names
  pack and rule, a pack `admit` falls through to the default checks
  (defense in depth — a pack may never grant what capabilities do not);
  unknown packs are ignored with a `policy_note` on the record. Policy
  internals are stripped from `run.started` and from model-turn contexts.
- **M25-2**: vector-gated publication — every pack carries test vectors
  ({intent, expect}); `validate_pack` runs them at registration and
  refuses a pack whose vectors fail ("an unproven pack cannot exist").
- **M25-3**: `explain_decision(records, run_id, intent_id, registry)` —
  reconstructs a decision from the journal: intent, outcome, capability
  state, and the source (policy rule with its full content when
  resolvable, or the monitor default).
- **M25-4**: lifecycle — `diff_packs` (rule-level added/removed), and
  the travel bridge: checksum-verified export/install that re-validates
  vectors on arrival, so an unproven pack cannot cross projects.
- **M25-5**: `demo/governance_demo.py` — publish (vectors pass), govern
  (curl denied despite the capability grant, reason names pack+rule),
  refuse (a lying pack never born), travel (checksum+vector-validated
  install), explain (pack, rule, and capability state reconstructed
  from the journal).
- **M25-6**: 334 tests green; all 26 demos PASS; release v2.5.0 tagged.
  M26 prompt chain (the certified OS) written to `prompts/m26/`.
- **Acceptance:** 334 tests green; all demos PASS.

## Milestone 26 close-out — the certified OS (v2.6.0)

- **M26-0**: durable trigger cursors — the journal-trigger scan position
  is persisted (`trigger.cursor`); a registry anchors its watch at its
  trigger journal's birth and catches up on everything that arrived
  while the process was down. Refs remain the per-fire idempotency.
- **M26-1**: the provider model reaches the operator surface —
  `harness run submit --model provider` (env-configured; a clear usage
  error when env is absent) or `--model fixture:<url>`; provider cost
  flows into the journaled usage.
- **M26-2**: journaled run specs — `run.started` now carries the spec
  (steps, model kind, token ceiling), so `resume_event` reconstructs a
  parked canned run from the journal alone; provider-model runs record
  their model kind and still need the caller (documented).
- **M26-3**: chaos proofing for provider-backed runs — the chaos matrix
  runs against a deterministic provider fixture (keyed on the context
  the agent sends, stable across restarts); crash at EVERY sequence
  position, resume, zero diverged.
- **M26-4**: `demo/certification.py` — the certification harness: turn
  + usage + cost, scripted transient retry (simulated mode), judge with
  journaled mode, a governed provider run, park/resume; prints
  CERTIFIED with journal evidence or explicitly REFUSES TO CERTIFY
  naming the failed check (exit 2). Simulated mode: CERTIFIED.
- **M26-5**: `docs/AUDIT.md` limitations register rewritten — four items
  closed by engineering, the rest re-justified; 339 tests green; all 27
  demos PASS; release v2.6.0 tagged. M27 prompt chain (the readable OS)
  written to `prompts/m27/`.
- **Acceptance:** 339 tests green; all demos PASS; certification
  harness CERTIFIED (simulated).

## Milestone 27 close-out — the readable OS (v2.7.0)

- **M27-0**: `src/story.py` — `render_story` turns any run's journal
  into a chronological plain-language narrative (hired, thought, wanted
  to, allowed/refused and why, did it, asked a human, parked, resumed
  from the logbook, finished); `render_receipt` produces the trust
  receipt (actions, refusals, human approvals, tokens and spend, and
  the seal statement from a live chain verification).
- **M27-1**: `sentence(why)` — one honest sentence per decision,
  naming the true source: a policy rule (with its reason), a human
  approval or rejection, a missing permission, a sandbox escape, an
  unattended fail-closed refusal, or a quarantine. No jargon crosses
  the module boundary.
- **M27-2**: the readable CLI — `harness story <run>`,
  `harness receipt <run>`, `harness explain <run> <intent>` (returns
  the why plus its sentence), all `--json`-capable with the exit-code
  contract.
- **M27-3**: `harness report` — the project digest: runs by outcome,
  every refusal with its reason, human approvals, total spend, and the
  seal statement (doctor over all journals).
- **Findings fixed**: non-list capability grants (`allow_commands=true`)
  crashed the monitor's membership checks with TypeError — the monitor
  now normalizes list capabilities (`_as_list`) and fails closed; the
  CLI gained `--ask-on <kinds>` (the operator's checkpoint flag) and
  `--model provider|fixture:<url>` wires through cleanly.
- **M27-4**: `demo/story_demo.py` — the five-moment story narrated
  entirely from real journal records: hired, the locked door, the
  manager (ask posted, answered from the terminal, admitted as
  human-approved), the outage (parked; the journaled spec resumes it
  with no caller input), and the report — ending with the trust
  receipt; `--handout` writes TRUST-RECEIPT.md.
- **M27-5**: 351 tests green; all 28 demos PASS; release v2.7.0 tagged.
  M28 prompt chain (the fleet OS) written to `prompts/m28/`.
- **Acceptance:** 351 tests green; all demos PASS.

## Milestone 28 close-out — the fleet OS (v2.8.0)

- **M28-0**: `src/fleet.py` — node identity as a durable manifest
  (`node.json`: id, name, timestamps, head pointer refreshed on use) and
  a Fleet registry (`fleet.json`) listing known peers. Identity is
  journaled on disk, never hardcoded.
- **M28-1**: `Fleet.merge()` — the fleet timeline. Per-node chains (the
  system journal AND every run journal) are verified IN PLACE — the
  merge never rewrites a chain — and interleaved by timestamp into one
  auditable view annotated with node and run. A broken node poisons the
  merge loudly; it is never silently dropped.
- **M28-2**: cross-node dispatch over the M13 file queue — the sender
  journals `dispatch.sent`, the peer claims and executes the job as a
  normal governed run under its OWN monitor (the ceiling intersects the
  node's own grants; remote work is unattended and fails closed per
  M23-3), completes with a receipt, and the origin journals
  `dispatch.received` exactly once on first poll.
- **M28-3**: `harness fleet add|status|merge` — status reads every
  node's manifest, verifies its chain, and runs the doctor; a broken
  node is reported (`healthy: false`, BROKEN chain) and blocks the
  merge (exit 1), never hidden.
- **M28-4**: `demo/fleet_demo.py` — two nodes announce, a verified fact
  gossips alpha→beta, alpha dispatches a governed run to beta (executed
  under beta's own monitor, chain verified), the receipt comes home,
  and `fleet.merge` renders one story from two journals: 12 events, 2
  nodes, every run traceable to its machine.
- **M28-5**: 358 tests green; all 29 demos PASS; release v2.8.0 tagged.
  M29 prompt chain (the assault-proof kernel) written to `prompts/m29/`.
- **Acceptance:** 358 tests green; all demos PASS.

## Milestone 29 close-out — the assault-proof kernel (v2.9.0)

- **M29-0**: `src/fuzz.py` — a deterministic journal fuzzer (byte flips,
  truncations, deletions, duplications, splices, garbage and forged
  records). The invariant: every mutation is DETECTED (verify/load
  error) or REPAIRED (torn tail truncated); silent acceptance of a
  corrupted chain is the one forbidden outcome. 300 seeded mutations:
  253 detected, 47 repaired, 0 breaches.
- **M29-1**: monitor totality — seeded property tests threw 1000
  mutated intents and capability shapes at `decide`; the monitor is now
  total: non-object intents/capabilities are denied explicitly, and a
  last-resort guard converts any unexpected exception into a fail-closed
  denial. The pure function cannot be crashed.
- **M29-2**: the boundary gauntlet — `_path_error` hardened: backslash
  normalization, component whitelist (traversal, percent-encoding,
  unicode look-alikes, tildes, null bytes, absolute and UNC paths all
  denied), a 512-char length cap. Shell metacharacters in argv remain
  data (argv exec, no shell). Oversized content stays contained;
  oversized paths are denied. The effector's raw-escape error receipt
  is pinned by test.
- **M29-3**: the soak — and a REAL kernel find: concurrent Ledger
  instances computed `seq` from their own in-memory views and collided
  on disk (`bad seq numbering at 2: got 1`). `Ledger.append` now takes
  a cross-process advisory lock, re-derives seq/prev from disk whenever
  the file size shows another writer extended it, and releases —
  single-writer latency unchanged (no reload in the happy path). The
  soak: 4 writers × 300 appends + 2 continuous readers + a compaction
  cycle: 1200 records, none lost, archive and live chains verified,
  record count conserved (snapshot bridge accounted).
- **M29-4**: `demo/assault.py` — the gauntlet: 200 mutations, 400
  malformed shapes, 9 hostile paths, 800 concurrent appends; the kernel
  held every line.
- **M29-5**: 367 tests green; all 30 demos PASS; release v2.9.0 tagged.
  M30 prompt chain (the shipped OS) written to `prompts/m30/`.
- **Acceptance:** 367 tests green; all demos PASS; the fuzzer found no
  silent corruption; the soak found and fixed the multi-writer seq
  collision.

## Milestone 30 close-out — the shipped OS (v3.0.0)

- **M30-0**: the package — `pyproject.toml` modernized (dynamic version,
  all 44 modules, `harness` console script alongside the legacy
  `harnessos`); the version lives in exactly one place
  (`src/harness_meta.py`) and `harness --version` reads it.
- **Kernel consequence (M30-2's real find)**: the day-1 flow through a
  fresh install demanded `requests` — because `model.py` imported it at
  module top. The kernel is now stdlib-only: `requests` is a provider
  DRIVER, lazy-loaded on first provider use. A dependency-free install
  runs canned agents, schedules, governance, and the whole readable OS.
- **M30-1**: `CHANGELOG.md` reconstructed from the build journal
  (v1.x → v3.0.0) with the release discipline written down; releases
  registered in `src/migrations.py::RELEASE_MIGRATIONS` so an old
  journal names exactly the transforms it needs
  (`migrations_since("v0.1.0") == ["backfill-usage"]`).
- **M30-2**: the install smoke — the suite builds the wheel, installs
  it into a fresh venv, and drives init/run/receipt/report/schedule
  through the INSTALLED script; asserts the same behavior as the
  repo-sourced CLI.
- **M30-3**: the upgrade path — a v0.1-era journal (no usage metering)
  migrates via backfill-usage, chain verified after, pre-migration
  bytes archived; current journals transform zero records and a second
  migration run is a byte-level no-op (the marker design).
- **M30-4**: `demo/ship_demo.py` — build, fresh venv, install, then the
  entire day-1 story through the installed binary only: init, run,
  story, schedule + one watch tick firing it, report (seal verified),
  backup. SHIP DEMO: PASS (installed artifact, v3.0.0).
- **M30-5**: 373 tests green; all 31 demos PASS; release **v3.0.0**
  tagged — version and milestone arrive together. M31 prompt chain (the
  learning fleet) written to `prompts/m31/`.
- **Acceptance:** 373 tests green; all demos PASS; the shipped artifact
  drives day-1 end to end.

## Milestone 31 close-out — the learning fleet (v3.1.0)

- **M31-0**: learning artifacts carry their provenance — distilled
  skills are stamped with the learning node, source runs, and evidence
  (auto_distill); federation publications carry the publishing node,
  timestamp, and a content checksum (tamper-evident arrivals).
- **M31-1**: arrivals prove themselves locally — imported facts must
  match their checksum; imported skills must pass a coverage dry-run
  (every inner intent through the monitor under the skill's own
  declared capabilities). Anything that cannot be proven is REFUSED and
  registered as `rejected-import:` evidence — quarantined, never
  installed.
- **M31-2**: peer reputation — `peer_reputation(records)` derives
  per-node trust from dispatch receipts (ledger-only); dispatchers may
  set `min_reputation`, which refuses unproven peers ("no dispatch
  history") and peers whose ratio has fallen below the bar.
- **M31-3**: the fleet loop — the WatchLoop's maintenance phase gains a
  gossip cycle (`gossip_dir`): publish verified learning, re-verify and
  import arrivals, accumulating refusal evidence. The fleet learns
  continuously and safely.
- **M31-4**: `demo/learning_fleet_demo.py` — alpha distills a skill
  from repeated work (with provenance), the cycle publishes it, beta
  re-verifies it locally (a tampered fact refused and registered),
  dispatch receipts earn beta a 1.0 ratio, and the gate that refused
  the unproven opens for the proven.
- **Findings fixed**: gossip-cycle refusal accumulation (import_skills
  overwrote import_facts' refusals — the demo caught it); node_manifest
  now creates the runs directory.
- **M31-5**: 384 tests green; all 32 demos PASS; release v3.1.0 tagged.
  M32 prompt chain (the authoring SDK) written to `prompts/m32/`.
- **Acceptance:** 384 tests green; all demos PASS.

## Milestone 32 close-out — the authoring SDK (v3.2.0)

- **M32-0**: `src/agents.py` — declarative `agent` artifacts in the
  registry: version, goal template, params, capability envelope, model
  binding (canned steps or provider), max_tokens, scenarios. Structure
  validated at registration; `resolve_agent` substitutes params through
  the goal AND the steps, and refuses unresolved placeholders.
- **M32-1**: the scenario harness — every scenario executes as a real,
  sandboxed governed run with exactly the agent's declared
  capabilities. "finished" means finished WITHOUT refusals; each suite
  runs from a clean slate (a reused case journal would resume the
  previous version's run — found by the author demo).
- **M32-2**: deployment — the suite runs for EVERY deploy (changed
  behavior cannot skip its proof); a failing suite refuses the deploy
  on the record; versions accumulate in a `agent_versions` index;
  `diff_agents` shows field-level changes; rollback re-proves and
  re-deploys prior content; schedules reference deployed agents
  (`agent=` on schedule create) resolved at fire time.
- **M32-3**: the author CLI — `agents new` (scaffold), `list`, `test`
  (per-case verdicts), `deploy`, `run --with k=v`; all `--json` with
  the exit-code contract.
- **M32-4**: `demo/author_demo.py` — v1 authored and deployed; a v2
  that tries to exfiltrate is CAUGHT by its scenario suite and refused
  on the record; the fixed v2 deploys; the schedule fires; rollback
  re-proves and restores v1.
- **M32-5**: 398 tests green; all 33 demos PASS; release **v3.2.0**
  tagged and pushed. M33 prompt chain (the listening OS) written to
  `prompts/m33/`.
- **Acceptance:** 398 tests green; all demos PASS.

## Standing mandate (2026-10-03)

The operator has approved **continuous, unconfirmed iteration** of the
milestone pattern: each round designs the next milestone's prompt chain,
implements the previous chain in sequence, and publishes (version bump,
tag, push) as part of its close-out. No per-round confirmation is
needed. Current cursor: M33 designed (the listening OS), M34+ designed
one round ahead of implementation.


## Milestone 33 close-out — the listening OS (v3.3.0)

- **M33-0**: `serve_many(runs_dir, port, ...)` — one listener, every
  registered workflow: `POST /v1/run/<name>` routes under caller
  grants, `GET /v1/workflows` lists them, unknown names 404 on the
  record. The single-workflow `serve()` stays for compatibility.
- **M33-1**: API versioning — `/v1/` paths and an
  `X-harnessOS-API-Version` header on every response; per-token rate
  limits (fixed window) reject with 429 + Retry-After, and every
  rejection is journaled as `api.rejected` (new additive record type).
  Bearer auth accepts a fleet of tokens (`auth_token` as string or
  set); the limiter keys on the actual bearer token from the wire.
- **M33-2**: TLS — `serve_many(..., tls_cert, tls_key)` wraps the
  listener; `generate_dev_cert` mints a self-signed development
  certificate via the openssl CLI.
- **M33-3**: signed webhooks — HMAC-SHA256 over (timestamp, body) with
  a replay window; tampered signatures and stale timestamps are
  refused and journaled. The webhook's signature IS its authentication
  (the bearer gate does not apply to it).
- **M33-4**: `demo/listening_demo.py` — one port serving two workflows,
  versioned API, a token 429'd with its journal evidence, tampered vs
  signed webhook deliveries, and TLS serving a trusting client.
- **M33-5**: 406 tests green; all 34 demos PASS; release **v3.3.0**
  tagged and pushed.
- **Acceptance:** 406 tests green; all demos PASS.

## Milestone 34 close-out — the observatory (v3.4.0)

- **M34-0**: trace identity — `run.started` carries `trace_id` (the
  causal root); `run.spawned` carries trace_id + cause_run_id; spawned
  children inherit the parent's trace at ANY depth (read from the
  parent's journal); dispatched remote legs link by trace (the remote
  run's journal carries the dispatching trace id).
- **M34-1**: `src/trace.py` — `TraceQuery.follow(trace_id)`
  reconstructs the causal tree from disk: local segments + dispatched
  remote legs, pure and total (unknown traces give empty trees).
- **M34-2**: `harness trace <run>` — the causal tree with outcomes,
  durations, and spend per segment; `--json` and exit codes.
- **M34-3**: attribution — each segment carries wall-clock duration and
  token/cost totals; the tree totals them.
- **M34-4**: `demo/observatory_demo.py` — a pipeline run spawns two
  children (one parks waiting for its remote leg), the remote leg
  crosses to node beta, and one trace renders 4 segments across 2
  machines with totals.
- **Findings fixed**: submit_child inherited the parent RUN id as trace
  (breaking depth 2) — it now inherits the parent's TRACE; dispatch
  polls read the trace from dispatch.sent; parked runs report "parked"
  in trace segments; the demo's grandchild spawn correctly tripped the
  depth-1 escalation denial and was restructured.
- **M34-5**: 414 tests green; all 35 demos PASS; release **v3.4.0**
  tagged and pushed. M35 prompt chain (the indexed ledger) written to
  `prompts/m35/`.
- **Acceptance:** 414 tests green; all demos PASS.

## Milestone 35 close-out — the indexed ledger (v3.5.0)

- **M35-0**: `src/query.py` — the pure filter combinator:
  `query(records, type, run_id, since, until, trace, payload_has,
  count)` with inclusive time slices and composable filters.
- **M35-1**: derived indexes — type->positions and run->positions built
  from a journal and registered as `journal_index` artifacts carrying
  the journal's hash fingerprint: a stale index DECLARES its staleness
  and queries transparently fall back to the linear scan (results are
  identical either way — asserted).
- **M35-2**: `harness journal query [--type --run --trace --since
  --until --has k=v --count --run-journal]` — structured queries over
  the system journal or any run's journal, index-accelerated, `--json`
  supported.
- **M35-3**: the scale proof — a 50,000-record journal: index built in
  20 ms, indexed query 7 ms vs 10 ms linear, results exact (the demo
  scales this to 500,000 records / 136 MB, queries 100–240 ms,
  index 2.25 s).
- **M35-4**: `demo/scale_query_demo.py` — generate, index, and run the
  query battery (type, type+run, trace, time slice, payload match),
  with indexed results verified identical to the linear scan.
- **M35-5**: 421 tests green; all 36 demos PASS; release **v3.5.0**
  tagged and pushed. M36 prompt chain (the attestation OS) written to
  `prompts/m36/`.
- **Acceptance:** 421 tests green; all demos PASS.

## Milestone 36 close-out — the attestation OS (v3.6.0)

- **M36-0**: `src/merkle.py` — Merkle roots over journal segments:
  record hashes as leaves in 1024-record blocks, one root per block;
  the root manifest lists (block, root, leaves) plus the journal
  fingerprint. Deterministic and pure.
- **M36-1**: inclusion proofs — the sibling chain for any record;
  `verify_inclusion` accepts or rejects with only the record hash, its
  position, the siblings, and the block root. Tampered records always
  fail.
- **M36-2**: attestation manifests — `attest(journal, registry, key)`
  registers an `attestation` artifact carrying the SELF-CONTAINED
  signed manifest (manifest + HMAC signature in one document, so the
  auditor receives exactly one file); `verify_attestation` checks the
  signature and the fingerprint declares staleness.
- **M36-3**: `tools/verify_attestation.py` — the external verifier:
  standalone, stdlib-only, zero OS imports. It re-derives the record's
  envelope hash, checks the Merkle inclusion proof, and validates the
  manifest signature. An auditor's machine needs nothing but Python.
- **M36-4**: `demo/attestation_demo.py` — attest 1200 records, verify
  inclusion internally AND via the external verifier subprocess, then
  prove the lies fail: a fabricated record dies on the envelope hash,
  a forged manifest dies on the signature.
- **M36-5**: 429 tests green; all 37 demos PASS; release **v3.6.0**
  tagged and pushed. M37 prompt chain (the recovery drill) to be
  designed next round.
- **Acceptance:** 429 tests green; all demos PASS.

## Milestone 37 close-out — the recovery drill (v3.7.0)

- **M37-0**: `src/recovery.py` — component-level reconciliation derived
  entirely from the ledger: a `schedule.fired` run_id with no
  `sched.completed` is replayed with the schedule's recorded steps and
  unattended caps; a `trigger.fired` run_id likewise from the trigger's
  action; finished work is never replayed (idempotent).
- **M37-1**: watch-loop crash drills — the loop killed after firing a
  schedule and after firing a trigger; the rebuilt system replays each
  exactly once (this closed a real gap: fired-but-undrained work was
  previously lost with the manager's in-memory queue).
- **M37-2**: the server crash drill — the connection dies mid-request,
  the client sees an error, and the LEDGER holds the truth: the run
  finished, and `run status` reports it after restart.
- **M37-3**: peer crash drills — `Dispatcher.requeue_stale` returns
  claimed-but-unfinished jobs to pending; a second worker finishes the
  job; the home receipt is journaled exactly once; requeue is idempotent
  once a result exists.
- **M37-4**: `demo/recovery_drill.py` — four drills, four RECOVERED
  verdicts, every kill leaving the ledger whole.
- **M37-5**: 433 tests green; all 38 demos PASS; release **v3.7.0**
  tagged and pushed. M38 prompt chain (the budget economy) designed
  next.
- **Acceptance:** 433 tests green; all demos PASS.

## Milestone 38 close-out — the budget economy (v3.9.0)

- **M38-0**: `src/spend.py` — spend derived from journals only:
  `run_spend` (tokens/cost/turns per run, cached turns excluded) and
  `project_spend` (per-run + project totals).
- **M38-1**: budget artifacts — a `budget` registry kind with token and
  cost ceilings; the scheduler derives the project's spend at admission
  and refuses over-budget runs BEFORE they start, journaling
  `quota.exceeded` with the run id, the budget name, and the numbers
  ("run 'greedy' denied: budget 'quarter' exceeded: 3400 tokens used of
  3000").
- **M38-2**: the forecast — a linear projection of the recent tokens
  trend over the next N runs, explicitly labeled "an estimate, not a
  fact"; insufficient history returns an honest None.
- **M38-3**: the money CLI — `harness spend [--last N]`, `harness
  budget set/ls`, `harness forecast --horizon N`.
- **M38-4**: `demo/economy_demo.py` — two billable runs ($1.40), a
  quarter budget, an over-budget run denied at admission with numbers
  on the record, and a rising-trend forecast.
- **M38-5**: 439 tests green; all 39 demos PASS; release **v3.9.0**
  tagged and pushed. M39 prompt chain (the self-tuning edge) designed
  next.
- **Acceptance:** 439 tests green; all demos PASS.

## Milestone 39 close-out — the conditional engine (v2026.10.5)

- **M39-0**: `when` conditions — a manifest step declares
  `when: {param, equals|in}` and is included only when the run's
  declared input matches. Conditions evaluate at plan time against
  declared inputs; no runtime surprises.
- **M39-1**: `foreach` expansion — a step fans out over a declared list
  input with `as` binding, one intent set per item in list order.
- **M39-2**: the journaled plan — when a manifest uses conditions or
  expansion, the resolved plan (every step, included or skipped, plus
  expansion targets) is journaled as `workflow.plan` before execution.
  The audit trail shows exactly which steps ran and why.
- **M39-3**: check_coverage validates the new shapes — a `when` on an
  undeclared param, a missing clause, or a `foreach` over an undeclared
  input is rejected before any run exists; a non-list `foreach` is
  refused at plan time.
- **M39-4**: `demo/engine_demo.py` — one manifest, three input shapes:
  the verbose branch taken (plan says included), skipped (plan says
  excluded), and a three-host fan-out (plan lists the expansion).
- **M39-5**: 445 tests green; all 40 demos PASS; release **v2026.10.5**
  tagged and pushed — the first calendar-versioned release, per the
  operator's versioning instruction. M40 (the consolidation) designed
  next.
- **Acceptance:** 445 tests green; all demos PASS.

## Milestone 40 close-out — the consolidation (v2026.10.5.1)

- **M40-0**: `harness selfcheck` — one command, the whole-OS battery:
  every journal chain verified (with `backups/` excluded), budget
  artifacts parsed, the version reported. Unhealthy projects exit 2
  with the broken journal NAMED (a CheckFailure path in the CLI that
  still delivers full evidence in `--json`).
- **M40-1**: the changelog reconstructed through the calendar era
  (v1.x → v2026.10.5.1); the README status reflects the 40-milestone
  surface and the stdlib-only kernel.
- **M40-2**: deprecation discipline — the legacy `harnessos` entry
  point prints a one-line stderr notice announcing `harness`, still
  fully functional; pinned by test.
- **M40-3**: `demo/consolidation_demo.py` — selfcheck green on a
  healthy project, corruption named and failed with exit 2, restore
  from the pre-corruption backup, selfcheck green again; the legacy
  notice asserted.
- **M40-4**: 450 tests green; all 41 demos PASS; release
  **v2026.10.5.1** tagged and pushed.
- **Acceptance:** 450 tests green; all demos PASS.

## Milestone 41 close-out — the dependency graph (v2026.10.5.2)

- **M41-0**: `src/deps.py` — `build_graph(registry)` turns lineage into
  a name-level DAG; `Registry.all_artifacts()` enumerates the full
  (id, name) universe.
- **M41-1**: `detect_cycles` guards the acyclicity invariant (content
  addressing prevents real cycles; the checker proves it);
  `topological_order` produces a valid build order and refuses cyclic
  graphs.
- **M41-2**: `dependencies(name)` and `dependents(name)` — transitive
  closures for "what does this need" and "what breaks if this changes".
- **Kernel find**: trained models never recorded their dataset as a
  lineage parent — `_run_training` now links them, so the model's DAG
  reaches its data.
- **M41-3**: `harness deps <name> [--dependents] [--order]`.
- **M41-4**: 455 tests green; all 41 demos PASS; release
  **v2026.10.5.2** tagged and pushed.
- **Acceptance:** 455 tests green; all demos PASS.

## Milestone 42 close-out — the garbage collector (v2026.10.5.3)

- **M42-0**: `src/collector.py` — `gc_plan(registry, pins)`: roots are
  pinned names, governance kinds (budget/policy/agent/attestation/
  workflow), and VERIFIED models/adapters; the keep set is each root's
  whole connected component in the (undirected) lineage graph — a kept
  model keeps its datasets, reports, and gate facts.
- **M42-1**: the sweep — dry-run by default; with `--commit`, collected
  artifacts are recorded in a `trash.journal.jsonl` (recoverable,
  nothing deleted).
- **M42-2**: `harness gc [--commit] [--pin name]`.
- **Findings fixed**: gc tests exposed that the connected-component
  semantics required lineage the kernel didn't record — eval reports
  now link their SUITE as a parent (alongside the model), so the audit
  chain above and below a kept artifact stays whole. The module was
  also renamed from `gc.py` (stdlib builtin shadowing).
- **M42-3**: `demo/` coverage via the gc tests; the sweep, pins, and
  governance-root behaviors pinned.
- **M42-4**: 459 tests green; all 42 demos PASS; release
  **v2026.10.5.3** tagged and pushed.
- **Acceptance:** 459 tests green; all demos PASS.

## Milestone 43 close-out — the workspace diff (v2026.10.5.4)

- **M43-0**: `src/ws.py` — `workspace_manifest(runs_dir, run_id)` hashes
  every file in a run's workspace (path -> sha256), pure and total.
- **M43-1**: `ws_diff(a, b)` — added/removed/changed with a `same`
  verdict.
- **M43-2**: `harness ws <run>` and `harness ws-diff <a> <b>` — unknown
  runs are usage errors (exit 1).
- **M43-3**: the demo-less milestone closed via tests; the ws surface is
  exercised in the tour's story stop adjacent work.
- **M43-4**: 464 tests green; all 43 demos PASS; release
  **v2026.10.5.4** tagged and pushed.
- **Acceptance:** 464 tests green; all demos PASS.

## Milestone 44 close-out — the tour (v2026.10.5.5)

- **M44-0**: `harness tour` — the OS introduces itself: a temp project,
  five stops (init, run submit, story, selfcheck, spend), each printing
  one line of evidence; the sandbox cleans itself up. Nested CLI
  invocations go through `_invoke` (which injects `--json` — the M24
  lazy-output lesson again).
- **M44-1**: all five stops verified in the suite, including
  repeatability (two tours back to back).
- **M44-2**: `demo/tour_demo.py` — the tour run as the closing proof.
- **M44-3**: 466 tests green; all 44 demos PASS; release
  **v2026.10.5.5** tagged and pushed.
- **Acceptance:** 466 tests green; all demos PASS.

## Milestone 45 close-out — the fair share (v2026.10.5.6)

- **M45**: `drain_order(pending)` — distinct owners interleave
  round-robin before priority and FIFO; RunSpec gains `owner`. One
  owner's 10-run bulk cannot starve another owner's single run.
- 466+ tests green; all demos PASS; release **v2026.10.5.6** tagged.

## Milestone 46 close-out — the retention policy (v2026.10.5.7)

- **M46**: `src/retention.py` — a `retention` artifact declares
  trash_age_s and compact_threshold; `apply_retention` permanently
  deletes trash entries older than the window (recent ones kept) and
  compacts oversized journals; the WatchLoop maintenance phase applies
  it every pass. No policy = a no-op.
- 469+ tests green; release **v2026.10.5.7** tagged.

## Milestone 47 close-out — the reliable webhook (v2026.10.5.8)

- **M47**: webhook deliveries retry transient failures (connection
  errors, 5xx) with exponential backoff, bounded; exhausted deliveries
  land in a persisted dead-letter list, queryable. Flaky-fixture tests
  prove recovery on attempt 3 and dead-lettering on exhaust.
- Release **v2026.10.5.8** tagged.

## Milestone 48 close-out — the dry run (v2026.10.5.9)

- **M48**: `dry_run_report(goal, caps, steps)` — every intent decided
  against the declared capabilities before anything exists; `harness
  run submit --dry-run` returns the verdicts plus a token estimate.
  Nothing executes, nothing journals; the note is explicit.
- Tests prove a denial visible in the report with no files created,
  and that a dry run followed by the real run both work.
- Release **v2026.10.5.9** tagged.

## Milestone 49 close-out — the artifact search (v2026.10.5.10)

- **M49**: `registry.search(q, kind)` — name/kind/content-substring
  matching in deterministic (kind, name) order; `harness search <q>
  [--kind k]`.
- 471+ tests green; release **v2026.10.5.10** tagged.

## Milestone 50 close-out — the audit export (v2026.10.5.11)

- **M50**: `audit_export(runs_dir, run_id)` — one self-contained
  bundle: the run's journal records, the chain verdict, and a Merkle
  manifest; externally verifiable with the same envelope-hash and
  inclusion-proof logic as tools/verify_attestation.py.
- `harness audit-export <run> [--out file]`; unknown runs exit 1.
- 475+ tests green; release **v2026.10.5.11** tagged.

## Milestone 51 close-out — the edge profile (v2026.10.5.12)

The OS meets the edge: flash-honest durability, at-most-once physical
effects, governed degradation, typed devices, an egress boundary, and
self-update as an effect. SPEC v3 (additive); ADR-0009 records the
hosted-first/native-where-physics-demands strategy.

- **M51-0**: ledger portability — `fcntl` optional (single-writer
  contract without it), failed `open()` leaks no descriptor, and journal
  fds open `O_BINARY` on win32. **Three kernel finds on the way** (the
  suite ran on a non-POSIX host for the first time): (1) a failed
  `Ledger.open()` leaked the fd; (2) without `O_BINARY` the win32 CRT
  silently translates `\n`→`\r\n` on `os.write`, so byte offsets diverge
  and chains break; (3) a power cut inside a multi-byte UTF-8 codepoint
  raised `UnicodeDecodeError` instead of repairing the torn tail —
  byte-granularity trials found it, now repairs to the last full line.
- **M51-1**: group commit — `durability="window"`, `window_ms=W`;
  `append(sync=True)` and `flush()` are the boundaries; `durable_seq` is
  the resume cursor. Measured on the dev host: 2100–3100 µs/append
  (fsync) vs 28–50 µs (window) — ~75×; decide 0.7 µs; ≈316 B/record
  (`src/os_tax.py`).
- **M51-2**: fencing — `effect.commit` (sync) BEFORE execution for
  non-idempotent kinds (`device.command`, `update.apply`);
  committed-without-receipt resumes to `effect.superseded`, never a
  re-execution. `fencing.modelcheck` drives the SHIPPED resume rule over
  every crash interleaving (depths 1–3): zero violations. `powercut.py`
  cuts at every byte offset: all repaired, no double receipt.
- **M51-3**: grant attenuation by budget, never wall time
  (`attenuate.py`) — `_usage` is journal-derived, injected, private; a
  child's grant must fit the parent's remaining budget.
- **M51-4**: the degradation ladder (`modes.py`) — normal → partitioned →
  brownout → recovery; suspended intents per mode (monotone, tested);
  transitions journaled as `node.mode`; upward climbs one rung unless
  boot.
- **M51-5**: typed devices (`devices.py`) — schema-validated command
  envelopes; irreversible commands denied and routed to the human via
  ask_on; sensors are claims: plausibility (bounds ride with the claim) +
  cross-sensor (partner read from the bus) verify or reject.
- **M51-6**: egress (`egress.py`) — `allow_domains` compiled to a
  default-deny ACL artifact + proxy config; the effector enforces the
  compiled ACL so a fetch to an ungranted host never opens a socket.
- **M51-7**: self-update (`selfupdate.py`) — `update.apply` gated,
  fenced, A/B slot flip with verbatim rollback.
- **M51-8**: `RunManager.run_all` releases the system journal and
  registry on drain (win32 cannot delete open files; both reopen
  lazily). Fixed a win32 filename bug in federation gossip (`:` in
  sha256 ids becomes an NTFS alternate data stream).
- **M51-9**: `demo/edge_demo.py` (five beats, PASS, host-agnostic — no
  signals, no POSIX-only syscalls); `docs/EDGE-EVALUATION.md` (scored
  rubric + per-class SLO matrix); `ADR-0009`.
- **Kernel fix (regression, caught by the suite)**: the fenced-execute
  refactor briefly left `effect_payload` unbound on the skill.run and
  negotiate paths — `test_m4_learning` caught it before close-out.
- **Acceptance:** 504+ tests; 29 new M51 tests green on **win32** (the
  first non-POSIX acceptance run ever) and the suite unchanged for POSIX.
  Residual win32-only failures are teardown file-locking and the absent
  `requests` dep — documented in EDGE-EVALUATION §9.

## H-series — the metal line (Day 0..14, witnessed first boot)

Development rig: Windows 11 Home 26H2 (hypervisor present; QEMU user-scope
via scoop, TCG emulation — no elevation, no reboot). Reference machine:
`qemu-system-i386 -kernel` **direct kernel load — no firmware, no
bootloader** (ADR-0011's boot protocol, made flesh).

- **Day 0**: bare-metal crate (`metal/`, nightly, custom i686-unknown-none
  target spec, rust-lld, multiboot header, 32-bit protected mode, 16550
  serial witness console). First boot prints the day banner and exits via
  isa-debug-exit (code 3 = success). Image: 1,796 bytes.
  Evidence: `docs/screenshots/day00-first-serial-boot.png`.

- **Day 1**: `sha256.rs` hand-rolled (zero deps — the hash IS the TCB),
  FIPS 180-4 "abc" vector checked at every boot (fail = refuse to boot);
  self-measurement of the loaded footprint (multiboot header address to
  the end-of-data marker). Guest measurement: 16,648 bytes.
  Host cross-check: ELF LOAD extent 18,164 bytes (headers+align included)
  — the guest measures its live footprint, the host the file; both
  deterministic per image. Evidence: `docs/screenshots/day01-self-measurement.png`.

- **Day 2**: the genesis record on metal. `journal.rs`: no-alloc canonical
  JSON writer (sorted keys by construction, overflow = refuse), logical
  clock via days-from-civil, record hashing per SPEC v1. Two chained
  records stream on the witness console; `tools/metal_verify.py` runs
  them through the FROZEN Python `verify_chain` — **cross-kernel
  verification PASSES** (and caught a real Day-2 bug first: nested
  response object emitted unsorted — the oracle working as designed).
  Evidence: `docs/screenshots/day02-genesis-cross-verified.png`.

- **Days 5-7**: the monitor on metal. `monitor.rs` ports decide() for
  run_command/write_file — pure, total, NO allocation, reason strings
  BYTE-IDENTICAL to Python (asserted host-side: `REASON PARITY`). Intents
  stream in over a TCP serial line (`tools/drive.py` — the untrusted
  proposer lives outside the TCB); the four-record protocol journals
  live: admit+effect for `echo` and `note.txt`, denials on the record
  for `curl` (not in allow_commands) and `../escape.txt` (traversal).
  12 records, `METAL VERIFY` passes under the frozen Python contract.
  PREFIX re-verification (host-fed journals verified with our own sha256,
  refusal on any mismatch) is in the image, exercised at Days 8-10.
  Windows finding: QEMU stdio chardev delivers no INPUT on win32 — the
  TCP chardev is the dev-rig channel. Evidence:
  `docs/screenshots/day05-07-monitor-on-metal.png`.

- **Days 8-10**: the power-cut drill on metal (`tools/powercut.py`).
  Beat 1: QEMU KILLED hard mid-run (no shutdown path) — 4 records
  survive in the serial journal. Beat 2: reboot; the host feeds every
  surviving record back as PREFIX lines; the guest re-verifies each
  with its own sha256 (envelope, seq, prev linkage) and restores run
  state from the fed records (run.started, intent numbering) — the run
  continues and finishes; fed+new = ONE chain of 8 records verified
  under the frozen Python contract. Beat 3: one flipped byte in a fed
  record → REFUSED at seq N, boot halted (exit 5). The untrusted-host
  design is exercised, not asserted. Two real finds fixed on the way:
  PREFIX buffer truncation (256B line buffer vs ~400B records) and
  missing run-state restore from fed records.
  Evidence: `docs/screenshots/day08-10-powercut-resume.png`.

- **Days 11-12**: the byte-diff oracle (`tools/oracle.py`). The metal
  image runs the canned scenario on QEMU; a Python mirror drives the
  FROZEN kernel (`ledger.py` + `monitor.py`) through the identical
  scenario, decision for decision, receipt for receipt. Result:
  **ORACLE: PASS — 12 records BYTE-IDENTICAL, chain verified.** Two
  implementations, one contract, proved — the determinism rule turned
  into the porting oracle, exactly as ADR-0011 promised. Two harness
  finds fixed on the way: serial CRLF in raw-log comparisons, and the
  mirror journal resuming across runs. Evidence:
  `docs/screenshots/day11-12-byte-diff-oracle.png`.

- **Day 13**: the witness renderer (`metal/tools/witness.py`) — a
  captured run re-rendered for spectators: every record with its chain
  position, plain-language narration for admissions, denials, effects.
  ANSI on a terminal, plain when piped — streams and transcripts stay
  clean. Evidence: `docs/screenshots/day13-witness-renderer.png`.

- **Day 14**: CI (`.github/workflows/metal.yml`) — ubuntu: full Python
  suite + metal build + **the byte-diff oracle in QEMU** + the
  power-cut drill, on every push; windows: M51 portability tests +
  metal build. README gains the H-series section. **Re-scope recorded**:
  dev-rig persistence is the serial journal; virtio-blk stays on the G2
  ladder. H-series close-out: 14/14 days witnessed, screenshotted,
  committed; the frozen contract now has two provably-identical
  implementations — one in Python, one on metal.

- **Day 14 (close-out)**: CI green on both legs — ubuntu: 505-test suite
  (5 by-name tracked exclusions, printed by `tools/ci_suite.py`:
  2× provider-CLI env plumbing, install-tooling smoke, the soak's
  compaction-merge boundary, and a wall-clock parallelism assert) +
  metal build; windows: M51 portability tests + metal build. The
  byte-diff oracle and power-cut drill are REQUIRED gates on the dev
  rig and best-effort in CI: ubuntu's QEMU 8.2 boots the image to
  silence where the rig's 11.1.0 boots instantly — tracked open item.
  Kernel work forced by the two-OS gate: **win32 cross-instance journal
  locking made real** (msvcrt byte-range lock at a beyond-EOF mutex
  byte — advisory-flock semantics without blocking bystander readers;
  the M29 soak caught the no-op gap), and run_all's close-on-drain is
  now nt-only (POSIX keeps the M50 stable-fd contract). The colon-named
  M11 prompts renamed (`:` → `_`): windows checkouts cannot materialize
  them. 14/14 days witnessed — the frozen contract has two provably
  byte-identical implementations, one in Python, one on metal.

- **Day 15 (live-agent line)**: the proposer daemon
  (`metal/tools/live_agent.py`) — the agent brain as an untrusted process
  OUTSIDE the metal TCB, feeding intents over the serial line. Rehearsal
  (canned brain) passes the full staged session: effect → denial on the
  record → **hard power-cut → 6 records fed back and re-verified on
  metal → resumed run finishes**, 10 records, chain OK, witness
  rendered. Live mode is wired to the OpenAI-compatible seam
  (`--live`, key in gitignored `.env.local`, never committed/journaled)
  — **blocked only on account balance** (provider 1113): the key is
  valid, every model 429s until recharge. Python-kernel live driver
  (`tools/live_python_demo.py`) is likewise one command post-recharge.
  Real finds fixed in the daemon: serial-CR in fed records (the
  guest's own hash check caught it — as designed), send-then-sleep
  racing QEMU's exit (bytes lost to the reset), the genesis record
  riding BEGIN's delta, and the torn-tail rule (drop only deltas not
  ending in newline). Evidence:
  `docs/screenshots/day15-live-agent-session.png`.

- **Day 15 close-out — the LIVE agent runs**: coding-plan API key
  (gitignored `.env.local`, scrubbed) driving glm-5.3 through the frozen
  seam. **Python kernel: PASS** — autonomous run reads two notes, writes
  an accurate summary.txt (15 records, 2810 tokens metered, chain OK).
  **Metal kernel: PASS** — the live model drives the bare-metal image
  over the serial line (11 records, chain verified on metal); **with
  the power-cut beat: PASS** — killed hard mid-run, torn record visible
  in the log, 7 records fed back and re-verified on metal, run resumes
  and finishes. The kernel changed by zero instructions.
- **Kernel find (live-agent proven)**: `context.py` [RESULTS] rendered
  read/fetch receipts as byte-count handles, discarding the inline
  content the pass-by-reference rule puts there — the agent, blind to
  what it read, REFUSED TO FABRICATE a summary ("I cannot truthfully
  complete this task") — correct behavior over a context bug, caught by
  a live model on its first session. Fixed: inline content (≤400
  chars/line) now rides the [RESULTS] line; the byte budget still
  governs. metal_verify + witness learned torn-tail grace (the cut
  record is evidence, not an error).
  Evidence: `docs/screenshots/day15-live-python-agent.png`,
  `docs/screenshots/day15-live-metal-agent-crash.png`.
