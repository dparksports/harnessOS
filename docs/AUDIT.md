# harnessOS — Findings Register (post-M24 sweep)

Status: **zero open defects.** Every finding from the M21 regeneration
and the M22–M24 build chains is either fixed with a regression test or
waived with a written rationale. The final section lists *documented
limitations* — things deliberately not built, which are not defects but
should be read before any production claim.

## Fixed with regression tests (M21 regeneration — see commit dd43d94)

| # | Finding | Fix + test |
|---|---|---|
| O3 | Identical concurrent workflow submissions shared one journal | Deterministic first id, collision suffix under `_id_lock`; `TestWorkflowIdUniqueness` |
| O4 | At-least-once redelivery invisible in the audit trail | `run.resumed` carries `redelivers: [...]`; `TestRedeliveryVisibility` |
| O5 | `_journal_claim` single-use indirection | Inlined and deleted; poison/claim tests cover |
| O6 | Eval facts/reports did not pin their datasets | `dataset_sha256s` in reports + gate facts; `TestEvalDatasetPinning` |
| O10 | Registry reads crashed on a torn final line from a cross-instance append | Tolerant last-line reads (mid-file corruption still raises; readers never truncate); `TestRegistryCrossInstance` |
| kernel | `Ledger.open()` not idempotent under concurrent lazy open — records duplicated in memory | Ledger serializes open/reload/append/close; stress test |
| O1 | Server grant postures conflated: `grants={}` leaked full manifest caps | `None`/`{}`/named postures explicit in `serve()` + `run_workflow` intersection; `TestServerGrantPostures` (HTTP) |
| O7 | Manifest coverage needed a train-budget regression test | `TestManifestBudgetCoverage` (coverage-time rejection) |
| O9, M20-1, M20-2 | resilience_demo missing imports; scheduler/agent `cache_policy` type mismatch | Fixed in M20 (a273b21) |

## Fixed with regression tests (M22 — commit 5483e13)

| # | Finding | Fix + test |
|---|---|---|
| M22-A | `NumPyTrainer` was naive full-batch GD on raw features — diverged (NaN) on ill-conditioned and noisy data where `ToyTrainer` converged (the M8 stabilization never made it to the NumPy backend) | Both trainers share internal centering/scaling; checkpoint/init semantics aligned; convergence harness over three dataset families + resume-from-checkpoint (`TestNumPyConvergenceHarness`) |
| M22-B | LLM judge had no offline mode and journaled no mode marker | Three modes (live/fixture/unconfigured), journaled in verdict details, fail-closed live with transient retries; `TestLLMJudgeModes` |
| M22-C | Provider client had no retry/taxonomy/cost accounting | `ProviderTransientError`/`ProviderFatalError`, bounded backoff retries, `cost_usd` journaled; `TestProviderHardening` |
| M22-D | Secrets could ride into journals through payloads | Kernel-wide `redact()` in `Ledger.append`; env-only credentials (`from_env`); `TestSecretsDiscipline` |

## Fixed with regression tests (M23 — commit 704f874, M24 — commit 9171dae)

| # | Finding | Fix + test |
|---|---|---|
| M23-A | Journal triggers could misfire on pre-creation history | Watch cursor initialized at registry creation; `TestTriggers` |
| M23-B | A run parked via `run.wait` would re-execute its wait on resume | `_replay` treats `run.parked` as resolving the intent; `TestDurableWaiting` |
| M23-C | Unattended runs could block forever on the human queue | Monitor fails closed on ask for unattended runs unless `ask_preapproved`; `TestUnattendedGuards` |
| M24-A | `run status/list` read a lazily-opened system journal — saw nothing | CLI opens + re-reads from disk; `test_run_submit_status_list` |
| M24-B | Backup of an idle project contained no system journal (lazy `O_CREAT`) — restore could not repair one | CLI ensures the sysj exists before snapshotting; `test_backup_restore_roundtrip` |
| M24-C | Backup walked its own destination directory into the snapshot | `backup_namespace` excludes `backups/` |
| M24-D | `doctor` narration polluted `--json` output; dashboard used the list-valued module | Captured narration; switched to `auto.improvement_dashboard` |

## Waived (with rationale)

| # | Finding | Rationale |
|---|---|---|
| O2 | Registry read views are shallow copies | Deep-copying is O(content) on the hot path; contract documented: artifacts are read views, mutation unsupported |
| O8 | `assert_stable` unused in production | Kept as a tested public diagnostic; deliberately off the hot path — resume legitimately appends records, a production assert would false-positive |
| M20-3 | Gate facts carry no `claim_id` | Registry-scoped facts are looked up by name; believe-pipe claim ids are a different trust namespace — unifying would blur two models |

## Documented limitations (post-M26: closed items removed, rest re-justified)

Closed by M26 (commit to follow): journal-trigger downtime blindness
(durable `trigger.cursor`); no provider model on the operator surface
(`harness run submit --model provider|fixture:<url>`); parked-run resume
needing caller-supplied specs (canned specs now ride in `run.started`);
no crash-resume proof for provider-backed runs (the chaos matrix now
covers them against a deterministic fixture). The vendor path is
certified by `demo/certification.py` — CERTIFIED with journal evidence,
or an explicit refusal naming the failed check.

Remaining limitations, re-justified:

1. **No live external-vendor certification run has been executed.** The
   certification harness exists and certifies the simulated path; the
   LIVE path needs only `HARNESSOS_BASE_URL`/`HARNESSOS_API_KEY` and one
   run — it is an operational act, not missing engineering. Retry
   semantics are intentionally unscriptable against a real vendor.
2. **`model.merge` is a weighted linear soup** for 1-parameter linear
   models. TIES/DARE/tensor-level souping for real models is not
   implemented; the trainer seam is proven but tiny.
3. **HTTP surface is plaintext localhost** with bearer auth; one
   workflow per `serve()` process. TLS and multi-workflow routing
   deferred (M6-3).
4. **Cron subset only**: `*`, `N`, `*/N` — no ranges (`1-5`), lists
   (`1,2`), seconds, or timezone support beyond UTC.
5. **Registry read views are shallow copies** (waived O2 — contract
   documented); `assert_stable` remains a tested diagnostic off the hot
   path (waived O8); gate facts carry no `claim_id` (waived M20-3).
6. **Security audit is self-audit** (`demo/security_audit.py`, 14
   boundaries) — not an external penetration test.
7. **Fleet is coordination, not consensus**: nodes announce, merge
   journals, and dispatch work (M28), but there is no cross-node
   transaction or leader election; one WatchLoop per node.
