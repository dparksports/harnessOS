# harnessOS Capability Map (v2.1.0)

Every capability the OS ships, the milestone that introduced it, where it
lives, and how to see it working. The grand integration
(`demo/grand_demo.py`) exercises all of them in one scenario;
`test/test_m20_grand.py` asserts them in sequence.

## The kernel (M0–M1)

| Capability | Module | Journal evidence |
|---|---|---|
| Hash-chained append-only journal, fsync-durable, torn-tail repair | `ledger.py` | every record; `verify_chain` |
| Canonicalization + `sha256` record hashing (envelope v1) | `protocol.py` | `prev`/`hash` fields |
| Pure monitor: `decide(intent, capabilities) → admit/deny/ask` | `monitor.py` | `intent.admitted`, `intent.denied` |
| Effector: executes only admitted intents, emits receipts | `effector.py` | `effect.executed` |
| Agent loop: context → model → intent → monitor → effect | `agent.py` | `run.started` … `run.finished` |
| Workspace-scoped subprocess with traversal/absolute-path denial | `monitor.py`, `effector.py` | `intent.denied` (reason: traversal) |
| Scheduler: priorities, quotas, priorities in both drain paths | `scheduler.py` | `sched.enqueued/dequeued/completed` |

## Content addressing (M2)

| Capability | Module | Journal evidence |
|---|---|---|
| Content-addressed artifacts (`sha256:` of canonical content) | `registry.py` | `registry.published` |
| Dedup: identical publishes return the same artifact | `registry.py` | `deduped: true` |
| Lineage (parents) for every artifact | `registry.py` | `lineage.parents` |

## Model lifecycle (M3)

| Capability | Module | Journal evidence |
|---|---|---|
| Dry-run spec compiler; over-budget designs denied at admission | `monitor.py`, `manifest.py` | `intent.denied` (over budget) |
| Checkpointed, resumable training jobs | `scheduler.py`, `trainer.py` | `train.checkpoint`, `train.finished` |
| Eval gates: models born quarantined, eval flips the gate | `effector.py`, `registry.py` | `eval_report` + `fact:model-gate:*` |
| Adapters/finetuning on new data; parent immutability | `scheduler.py` | `train.started` (adapter) |
| Inference only for verified models (or own unverified) | `monitor.py` | `intent.denied` (quarantined) |
| Routers dispatch inputs across verified bases | `effector.py` | `effect.executed` (model_route) |

## Believe pipe (M5)

| Capability | Module | Journal evidence |
|---|---|---|
| Claims → verification → verified facts; downgrades only | `verifiers.py`, `registry.py` | `claim.observed`, `claim.verdict` |
| Quarantine: unverified claims never enter `[FACTS]` context | `context.py` | `[QUARANTINE]` section |
| Human approval queue (`ask` decisions park and resume) | `agent.py` | `intent.asked`, `decision.human` |
| LLM judges (env-gated, downgrade-only) | `verifiers.py` | `claim.verdict` |

## Speed (M7)

| Capability | Module | Journal evidence |
|---|---|---|
| Turn memoization keyed by (model identity, exact context bytes) | `turncache.py` | `model.turn` with `cached: true` |
| Model tiering (big.LITTLE): routine steps to the small tier | `tiering.py` | `model.turn` with `tier` |
| Readonly workflow replay on unchanged inputs | `scheduler.py` | `run.replayed` |
| Context prefix profiling / attribution | `profiler.py` | `prefix_share` report |

## Resilience (M8)

| Capability | Module | Journal evidence |
|---|---|---|
| Crash at any sequence position; at-least-once resume | `chaos.py`, `agent.py` | `run.resumed` |
| Chaos matrix: deterministic crash-at-every-position testing | `chaos.py` | — |
| Journal compaction with archived front chains | `ledger.py` | `journal.snapshot` |
| Additive-only journal migrations | `migrations.py` | `journal.migrated` |

## Platform (M6, M9–M12)

| Capability | Module | Journal evidence |
|---|---|---|
| Skills: named step sequences expanding inline through the pipeline | `agent.py`, `registry.py` | inner `effect.executed` |
| Skill packages: checksum-verified, signature-enforced install | `registry.py` | install receipt |
| Export→install bridge across projects | `registry.py` | registry journals both sides |
| Workflow serving over HTTP with bearer auth | `server.py`, `client.py` | run journals of endpoint runs |
| Memory index over all record types | `memory.py` | `memory.recall` effects |
| Prometheus-format metrics | `metrics.py` | — |
| Operational doctor | `doctor.py` | — |
| Namespace backup/restore | `backup.py` | backup dir |

## Learning (M14–M15)

| Capability | Module | Journal evidence |
|---|---|---|
| Skill auto-discovery from repeated successful patterns | `auto.py`, `distiller.py` | distilled skill artifacts |
| Budget auto-tuning from actual token usage | `auto.py` | budget suggestions |
| Chaos scenarios auto-generated from real journals | `auto.py` | scenario list |
| Improvement dashboard (runs, skills, cost decay) | `auto.py`, `improvement.py` | — |
| One-call maintenance cycle (compact + distill + tune + chaos + backup) | `auto.py` | all of the above |
| Cost curve: manual vs distilled skill | `learning.py` | decay ratio |

## Connectivity (M17)

| Capability | Module | Journal evidence |
|---|---|---|
| HTTP API with caller-grant narrowing | `server.py` | child run journals |
| Webhooks | `webhooks.py` | — |
| Client library | `client.py` | — |
| Delegation chains | `scheduler.py` | `grant.granted/revoked` |

## Extensibility (M18)

| Capability | Module | Journal evidence |
|---|---|---|
| Plugin API: custom intent kinds, verifiers, effector handlers | `plugins.py` | — |
| Plugins load without kernel modification | `plugins.py` | — |

## Social OS (M19)

| Capability | Module | Journal evidence |
|---|---|---|
| Negotiation protocol between agents | `effector.py`, `agent.py` | `negotiation.accepted/rejected` |
| Structured agent-to-agent messages | `effector.py`, `agent.py` | `agent.message` |
| Per-agent reputation from the system journal | `scheduler.py` | reputation report |

## Federation (M13)

| Capability | Module | Journal evidence |
|---|---|---|
| Gossip-based fact/skill exchange between instances | `federation.py` | federated artifacts |
| Remote compute dispatch (file-based job queue) | `dispatch.py` | job records |
| Cross-project workflows via the export→install bridge | `registry.py` | both registries |

## Grand integration (M20)

| Capability | Where |
|---|---|
| One scenario touching every subsystem | `demo/grand_demo.py` |
| Every subsystem asserted in sequence | `test/test_m20_grand.py` |
| Every optimization measured | `demo/perf_profile.py` |
| Every boundary probed from the outside | `demo/security_audit.py` |

## Living models (M22)

| Capability | Module | Journal evidence |
|---|---|---|
| OpenAI-compatible provider with bounded transient retries | `model.py` | — |
| Provider error taxonomy (transient retried, fatal fails fast) | `model.py` | — |
| Per-turn cost accounting (optional price sheet) | `model.py`, `agent.py` | `model.turn` usage `cost_usd` |
| LLM judge modes: live / fixture / unconfigured, journaled | `verifiers.py` | `claim.verdict` details |
| NumPy trainer with the M8 stabilization + convergence harness | `trainer.py` | — |
| Model merging through the real gate pipeline | `effector.py` | merged model gate status |
| Env-only credentials; secret-shaped strings redacted on write | `model.py`, `protocol.py`, `ledger.py` | `[REDACTED]` payloads |
| Dual-mode live demo (real provider vs fixture) | `demo/living_demo.py` | — |

## The always-on OS (M23)

| Capability | Module | Journal evidence |
|---|---|---|
| Cron-style schedules as ledger records | `schedules.py` | `schedule.created/fired/deleted` |
| Capabilities frozen at schedule creation; slot idempotency | `schedules.py` | fired runs' caps |
| Journal/file/webhook triggers, idempotent per ref | `triggers.py` | `trigger.created/fired` |
| Durable waiting: `run.wait` parks; events resume across restarts | `agent.py`, `scheduler.py` | `run.parked` + `run.resumed` |
| Unattended guards: fail-closed asks, `ask_preapproved`, quiet hours | `monitor.py`, `schedules.py` | denials + skipped slots |
| The WatchLoop: schedules + triggers + maintenance in one process | `watch.py` | all of the above |

## The operator console (M24)

| Capability | Module | Notes |
|---|---|---|
| One `harness` CLI, `--json` everywhere, exit codes 0/1/2 | `harness_cli.py` | thin surface over the kernel |
| Project scaffolding (`init`): config, runs, sample workflow, first schedule | `harness_cli.py` | idempotent; `--force` rewrites |
| Run ops: submit/status/list; approvals list/decide | `harness_cli.py` | decisions journaled |
| Observability: journal verify/tail, doctor, metrics, dashboard | `harness_cli.py` | verify exits 2 on chain break |
| Ops: serve, schedule add/ls/rm, watch (`--once`, `--now`), backup/restore | `harness_cli.py` | watch drives the M23 loop |

## The governance pack (M25)

| Capability | Module | Journal evidence |
|---|---|---|
| Declarative policy rules as registry artifacts | `policy.py` | `registry.published` (kind `policy`) |
| Pack denies/asks win; admits fall through (defense in depth) | `monitor.py`, `scheduler.py` | denials naming pack + rule |
| Self-testing packs: vectors gate publication | `policy.py`, `registry.py` | refusing ValueError |
| Journal-driven WHY: `explain_decision` | `policy.py` | reconstructed from intent.proposed/denied + run.started |
| Version diffing; checksum-verified, vector-validated travel bridge | `policy.py` | install refusals on the record |

## The readable OS (M27)

| Capability | Module | Notes |
|---|---|---|
| Run journals as plain-language stories | `story.py` | `render_story` |
| Trust receipts: actions, refusals, approvals, spend, seal | `story.py` | `render_receipt` |
| One-sentence honest decisions (policy/human/permission/sandbox/quarantine) | `story.py` | `sentence(why)` |
| `harness story / receipt / explain` | `harness_cli.py` | `--json` + exit codes |
| `harness report`: the auditable project digest | `harness_cli.py` | seal statement included |
| Monitor normalizes list capabilities (fail closed) | `monitor.py` | `_as_list` |

## The fleet OS (M28)

| Capability | Module | Notes |
|---|---|---|
| Node identity: durable manifests + peer registry | `fleet.py` | `node.json`, `fleet.json` |
| Fleet timeline: merged view, chains verified in place | `fleet.py` | `Fleet.merge()`; broken nodes poison loudly |
| Cross-node dispatch: governed run on a peer, receipt home | `fleet.py` | ceiling ∩ peer grants; unattended fail-closed |
| `harness fleet add/status/merge` | `harness_cli.py` | broken nodes reported, never hidden |

## The assault-proof kernel (M29)

| Capability | Module | Notes |
|---|---|---|
| Deterministic journal fuzzing: detected or repaired, never silent | `fuzz.py` | seeded, reproducible |
| Monitor totality: a decision for every input shape | `monitor.py` | fail-closed on malformed |
| Fail-closed path validation (traversal, encoding, length) | `monitor.py` | component whitelist |
| Cross-writer append correctness (flock + size-triggered reload) | `ledger.py` | M29-3 kernel fix |
| The soak: concurrent writers/readers/compaction conserved | `test_m29_assault.py` | 1200 records, 0 lost |
| The gauntlet demo | `demo/assault.py` | one verdict |

## The shipped OS (M30)

| Capability | Module | Notes |
|---|---|---|
| Installable package with `harness` console script | `pyproject.toml` | dynamic version |
| Single-sourced version | `harness_meta.py` | `harness --version` |
| Changelog + release discipline + per-release migration table | `CHANGELOG.md`, `migrations.py` | `migrations_since(release)` |
| Stdlib-only kernel; provider drivers lazy-loaded | `model.py` | day-1 needs zero third-party packages |
| Install smoke in the suite | `test_m30_ship.py` | fresh venv, installed script |
| Upgrade path proven on old journals | `test_m30_ship.py` | archive + verify + no-op idempotency |
| The ship demo | `demo/ship_demo.py` | day-1 from the installed artifact |

## The learning fleet (M31)

| Capability | Module | Notes |
|---|---|---|
| Provenance-stamped learning artifacts | `auto.py`, `federation.py` | node, source runs, checksum |
| Arrival re-verification: prove locally or quarantine | `federation.py` | checksum + coverage dry-run; `rejected-import:` evidence |
| Peer reputation from dispatch receipts | `fleet.py` | `peer_reputation`; `min_reputation` gate |
| The gossip phase in the watch cycle | `watch.py`, `fleet.py` | continuous, safe fleet learning |

## The authoring SDK (M32)

| Capability | Module | Notes |
|---|---|---|
| Declarative agent artifacts in the registry | `agents.py` | validated at registration |
| Scenario harness: prove before verify | `agents.py` | real sandboxed runs; clean slate per suite |
| Deploy/versions/diff/rollback | `agents.py` | failing suites refuse the deploy |
| Schedules reference deployed agents | `schedules.py` | resolved at fire time |
| `harness agents new/list/test/deploy/run` | `harness_cli.py` | `--json` + exit codes |

## The listening OS (M33)

| Capability | Module | Notes |
|---|---|---|
| One listener, many workflows | `server.py` | `serve_many`; `POST /v1/run/<name>` |
| API versioning in paths and headers | `server.py` | `X-harnessOS-API-Version` |
| Per-token rate limits with journaled rejections | `server.py` | 429 + Retry-After; `api.rejected` |
| Fleet-of-tokens bearer auth | `server.py` | string or set of tokens |
| TLS wrapping + dev certificate helper | `server.py` | `generate_dev_cert` |
| HMAC-signed webhooks with replay protection | `server.py` | signature = authentication |

## The observatory (M34)

| Capability | Module | Notes |
|---|---|---|
| Trace identity on causal links (spawn/dispatch/fork) | `agent.py`, `scheduler.py`, `fleet.py` | trace_id + cause_run_id, inherited at depth |
| Causal tree reconstruction | `trace.py` | `TraceQuery.follow` |
| `harness trace <run>` | `harness_cli.py` | outcomes, durations, spend per segment |
| Per-segment attribution (latency, tokens, cost) | `trace.py` | tree totals |

## The indexed ledger (M35)

| Capability | Module | Notes |
|---|---|---|
| Pure query combinator (type/run/time/trace/payload) | `query.py` | count mode; inclusive slices |
| Derived indexes as fingerprint-stamped artifacts | `query.py` | stale indexes self-declare; fallback is exact |
| `harness journal query` | `harness_cli.py` | index-accelerated |
| Scale: 500k records, indexed queries ~100–240 ms | `demo/scale_query_demo.py` | results identical to linear |

## The attestation OS (M36)

| Capability | Module | Notes |
|---|---|---|
| Merkle roots over journal segments | `merkle.py` | 1024-record blocks |
| Inclusion proofs for any record | `merkle.py` | verify with 4 fields, nothing else |
| Self-contained signed root manifests | `merkle.py` | `attestation` artifacts |
| External verifier (stdlib-only, no OS imports) | `tools/verify_attestation.py` | auditor-ready |

## The recovery drill (M37)

| Capability | Module | Notes |
|---|---|---|
| Component-level reconciliation from the ledger | `recovery.py` | fired-but-unfinished replayed exactly once |
| Dispatch claims survive dead peers | `dispatch.py` | `requeue_stale` |
| Lost responses tell the truth via the ledger | `recovery.py` | no phantom outcomes |
| The recovery drill demo | `demo/recovery_drill.py` | 4 kills, 4 recoveries |

## The budget economy (M38)

| Capability | Module | Notes |
|---|---|---|
| Spend derived from journals (tokens, cost, turns) | `spend.py` | cached turns excluded |
| Budget artifacts enforced at admission | `scheduler.py`, `spend.py` | `quota.exceeded` names the numbers |
| Trend forecasts labeled as estimates | `spend.py` | `forecast(horizon)` |
| `harness spend / budget set,ls / forecast` | `harness_cli.py` | `--json` + exit codes |

## The conditional engine (M39)

| Capability | Module | Notes |
|---|---|---|
| `when` conditions on manifest steps | `scheduler.py` | plan-time, declared params only |
| `foreach` fan-out over list inputs | `scheduler.py` | order-preserving, `as` binding |
| The journaled plan (`workflow.plan`) | `scheduler.py` | resolved steps + expansions recorded |
| Pre-run validation of conditions/expansions | `manifest.py` | undeclared params rejected |

## The consolidation (M40)

| Capability | Module | Notes |
|---|---|---|
| `harness selfcheck`: whole-OS battery | `harness_cli.py` | exit 2 names the broken journal |
| Deprecation discipline on the legacy entry point | `cli.py` | stderr notice, still functional |
| Changelog + README on the calendar release line | `CHANGELOG.md`, `README.md` | |

## The dependency graph (M41)

| Capability | Module | Notes |
|---|---|---|
| Lineage as a queryable DAG | `deps.py` | `Registry.all_artifacts` universe |
| Cycle detection + topological order | `deps.py` | invariant guard |
| Transitive dependencies/dependents | `deps.py` | impact analysis |
| `harness deps <name> [--dependents] [--order]` | `harness_cli.py` | |

## The garbage collector (M42)

| Capability | Module | Notes |
|---|---|---|
| Reachability-gated collection planning | `collector.py` | roots: pins + governance kinds + verified models |
| Connected-component keep sets (undirected lineage BFS) | `collector.py` | audit trail survives with its root |
| Dry-run default; recoverable trash on commit | `collector.py` | nothing deleted |
| `harness gc [--commit] [--pin name]` | `harness_cli.py` | |

## The workspace diff (M43)

| Capability | Module | Notes |
|---|---|---|
| Workspace manifests (path -> sha256) | `ws.py` | derived on demand |
| Added/removed/changed diff between runs | `ws.py` | `ws_diff` |
| `harness ws <run>` / `harness ws-diff <a> <b>` | `harness_cli.py` | |

## The tour (M44)

| Capability | Module | Notes |
|---|---|---|
| `harness tour`: five sandboxed stops with self-cleanup | `harness_cli.py` | init → run → story → selfcheck → spend |

## The fair share (M45)

| Capability | Module | Notes |
|---|---|---|
| Owner-fair drain order | `scheduler.py` | round-robin lanes, then priority |
| `RunSpec.owner` | `scheduler.py` | unset owners share one lane |

## The reliable webhook (M47)

| Capability | Module | Notes |
|---|---|---|
| Bounded retries with exponential backoff | `webhooks.py` | transient only |
| Dead-letter list, persisted and queryable | `webhooks.py` | never silently lost |

## The dry run (M48)

| Capability | Module | Notes |
|---|---|---|
| Plan-time decisions without execution | `scheduler.py` | `dry_run_report` |
| `harness run submit --dry-run` | `harness_cli.py` | estimates only |

## The artifact search (M49)

| Capability | Module | Notes |
|---|---|---|
| Name/kind/content-substring search | `registry.py` | deterministic order |
| `harness search <q> [--kind k]` | `harness_cli.py` | |

## The audit export (M50)

| Capability | Module | Notes |
|---|---|---|
| Self-contained audit bundles | `merkle.py` | records + chain verdict + Merkle manifest |
| `harness audit-export <run> [--out file]` | `harness_cli.py` | |

## The metrics v2 (M51)

| Capability | Module | Notes |
|---|---|---|
| Run duration histogram | `metrics.py` | Prometheus buckets |
| Per-workflow counters, budget gauges | `metrics.py` | |

## The readiness probe (M52)

| Capability | Module | Notes |
|---|---|---|
| Liveness (`/health`) vs readiness (`/v1/ready`) | `server.py` | 503 with findings when unfit |

## The LTS mark (M53)

| Capability | Module | Notes |
|---|---|---|
| Support matrix | `docs/SUPPORT.md` | platforms, Python, promises |
| Final selfcheck on a fresh install | `test_m53_lts.py` | v2026.10.5.14 = LTS |

## The twelve-version batch (M54–M65)

| Capability | Module | Notes |
|---|---|---|
| Idempotency keys | `scheduler.py` | retried submits dedupe |
| Dead-letter replay | `webhooks.py` | re-deliver, clear on success |
| Artifact tags + run annotations | `registry.py`, `harness_cli.py` | journaled |
| Schedule pause/resume | `schedules.py` | history kept |
| Wall-clock run timeout | `agent.py` | between-turn check |
| Budget alerts at 80% | `scheduler.py` | `budget.warn` once per budget |
| Nested workflows (depth ≤ 4) | `scheduler.py` | inlined with prefixed ids |
| Run listing filters, eval history | `harness_cli.py` | |
| Model retirement | `monitor.py` | retirement outranks the gate |
