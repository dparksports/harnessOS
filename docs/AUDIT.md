# harnessOS — Known-Issues Register (comprehensive, post-M9)

Full audit of the codebase after M9 convergence. Each finding names the
file, the issue, the severity, and the disposition (fixed / open / deferred
to a named milestone).

## Closed (fixed with regression tests)

| # | Finding | Fixed in | Evidence |
|---|---|---|---|
| C1 | `Ledger.open` lacked `O_APPEND` — multi-instance writers overwrote sibling records | M3 | `test_ledger.py` crash-sim + concurrency tests |
| C2 | `Registry._all_records` stale in-memory view — reads didn't reflect other instances' appends | M3 | `test_m3_registry.py` disk-truth test |
| C3 | `Registry.all()` collapsed same-content different-name artifacts | M3 | `test_m3_registry.py` per-name test |
| C4 | Reload race: `_applied_capabilities` reloaded the system journal outside the append lock | M6 | `test_m1_scheduler.py` concurrency tests |
| C5 | The chaos matrix caught a real resume bug: crash between `model.turn` and `intent.proposed` lost the turn's work | M8 | `test_m8_chaos.py` zero-diverged test |
| C6 | `Registry.all()` returned one entry per artifact id instead of per name | M9 | `test_m3_registry.py` per-name test |
| C7 | Ask-approved branch: `_maybe_claim` waiting marker was swallowed | M9-0 | `test_m9_completeness.py` |
| C8 | Ask-approved branch: `run.spawned` was not journaled | M9-0 | `test_m9_completeness.py` |
| C9 | Memory index didn't cover M3–M6 record types | M9-1 | `test_m9_memory.py` coverage test |
| C10 | Gate unification: `gate_status` didn't route through facts | M9-2 | `test_m3_gate.py` unchanged-pass test |
| C11 | `OpenAICompatModel` had no `model_for` — tiering was canned-only | M9-3 | `test_m9_convergence.py` fixture test |
| C12 | `run_workflow` didn't narrow capabilities by caller grants | M9-3 | `test_m9_convergence.py` narrowing test |
| C13 | Readonly replay freshness covered web only | M9-3 | deferred to M10-3 (file-external) |
| C14 | Registry `_all_records` was O(file) per call | M9-4 | concurrency stress test |
| C15 | Package signing was absent | M9-5 | `test_m9_signing.py` |
| C16 | Manifest validation didn't check skill-step coverage | deferred to M9-5 | (implemented in the same prompt set) |

## Open (real bugs — fix before production)

| # | Severity | Finding | File | Disposition |
|---|---|---|---|---|
| O1 | P1 | `server.py` accepts `grants` but never passes them to `run_workflow(caller_capabilities=...)` — served workflows get full manifest caps | `src/server.py` | M10-0 fix |
| O2 | P2 | `Registry._all_records` returns a shallow copy — nested dicts can be mutated by callers, corrupting the cache for subsequent reads | `src/registry.py` | P3 (stdlib limitation; document) |
| O3 | P2 | Concurrent workflow submissions with identical params share the same run id and journal — the lock serializes bytes but the replay/finish interleave is undefined | `src/scheduler.py` | M10-2 (preemption redesign handles this) |
| O4 | P2 | `_maybe_claim` returns a waiting marker in the normal admit branch, which causes `run()` to return `{"__waiting__": True}` before appending `effect.executed` — the effect DID execute (the HTTP GET fired) but the receipt is deferred to the resume, which re-executes the fetch. At-least-once is documented, but the double-fetch is invisible in the audit trail | `src/agent.py` | P3 (documented at-least-once) |
| O5 | P2 | `_journal_claim` is called from `_maybe_claim` for prior-rejection recording but is redundant with the direct journaling in the same method — the code path is correct but the helper is only used for one of two journaling sites | `src/agent.py` | P3 (cosmetic) |
| O6 | P2 | Eval fact doesn't include a content hash of the eval data — you can't detect if the underlying dataset changed after the fact was published | `src/effector.py` | M11 candidate |
| O7 | P2 | `manifest.py::check_coverage` doesn't dry-run `train.start`/`train.finetune` intents through the monitor's budget check — budget overruns in manifests are caught at runtime, not at coverage time | `src/manifest.py` | M11 candidate |
| O8 | P3 | `context.assert_stable` is defined but never called in production paths — the prefix-stability guard exists only in tests | `src/context.py` | M11 candidate |
| O9 | P3 | `demo/resilience_demo.py` has unused imports (`signal`, `time`) — harmless but lint-dirty | `demo/resilience_demo.py` | M10-0 lint pass |
| O10 | P3 | Registry reads (`_all_records`) can race a concurrent `register` write — a reader during a small `O_APPEND` write could see a partial line. The per-registry lock covers writes, but reads from a different Registry instance share no lock | `src/registry.py` | M11 candidate (cross-instance) |

## Deferred (by design, with rationale)

| Item | Deferred in | Rationale |
|---|---|---|
| Real GPU training dispatch | M3 | ToyTrainer proves the protocol; remote GPU is a deployment concern |
| LLM verifiers for the believe pipe | M5-1 | deterministic verifiers first; LLM judges need a trust model |
| Preemption (cooperative, not SIGKILL) | M1-1 | FIFO + fail-isolation was the M1 scope |
| Model merging (TIES/DARE/souping) | M3-5 | routing was the M3 composition mechanism; merging adds a new artifact type |
| Multi-tenancy hardening (auth, TLS, tokens) | M6-3 | localhost-only in the POC; auth is a deployment concern |
| Cross-project federation | M6-5 | projects are local namespaces; federation is a network concern |
| Cache-aware serving (provider KV cache integration) | M7 | prefix_share is measured; provider-side cache config is deployment-specific |
| Non-additive migrations | M8-3 | additive-only is the safe default; destructive migrations need a different trust model |

## Discovered during build (by prompt chain)

| Chain | Bug found | Fixed |
|---|---|---|
| M3 | O_APPEND missing → multi-instance corruption | yes |
| M3 | Registry stale in-memory view | yes |
| M3 | Registry.all() collapsed names | yes |
| M6 | Reload race in `_applied_capabilities` | yes |
| M7 | RunSpec duplicate keyword argument | yes |
| M8 | Trainer numeric overflow on ill-conditioned data | yes |
| M8 | Three-beats spawned system python (no requests) | yes |
| M9 | `_ask_decision` called with ask-file basename instead of intent id | yes |
| M9 | Claim ask files carried no intent_id (CLI assumed it did) | yes |
