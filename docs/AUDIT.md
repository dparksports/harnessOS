# harnessOS — Findings Register

Status: every finding from the M21 regeneration and the M22–M24 build
chains is fixed with a regression test or waived with a written
rationale. This register then read "zero open defects" — and an
independent code review (first section) found that it had been closed
too early: defects in every layer, among them a capability-delegation
escalation, an approval that was not bound to the intent it answered,
a skill verifier that verified anything, and a bare-metal kernel that
journalled a record which is not JSON while reporting its chain
verified. They are fixed, each with a regression test. The last section
lists *documented limitations* — boundaries of the design and things
not verified — which should be read before any production claim.

## The code review (v2026.10.5.52)

The tests are `test/test_review_kernel.py` (108),
`test/test_review_satellite.py` (40) and `test_review_packaging.py`
(3), plus tests rewritten in place (`test_m51_edge.py` — the power cut;
`test_m30_ship.py` — the version; `test_m46_retention.py` — the trash;
`test_m4_skills.py`, `test_m4_learning.py`).

Unless a test's docstring says otherwise, a test fails on the code
before the fix. To confirm that, all three files were run against a
pristine export of the pre-review tree (with import stubs for the names
the review introduced, so the modules could load at all): of 151 tests,
138 fail there. The 13 that pass are guards for behaviour that already
held, checks on the metal logs committed with the repository, or proofs
that a checker can fail — and each says so in its docstring. The
rewritten power-cut test fails there as well; its two companions are
guards.

### Kernel

| Where | What was wrong | What holds now | Pinned by |
|---|---|---|---|
| Delegation | A spawned child, a fork or a workflow could carry capabilities its grantor did not hold — keys the grantor lacked, raised ceilings, `allow_spawn` | One typed narrowing rule at every boundary (`attenuate.narrow_capabilities`): a list narrows to a subset, a number to a ceiling, a bool only where the grantor has it; an unheld key delegates nothing; `allow_spawn` and `_`-prefixed policy internals are never delegable | `TestCapabilityNarrowing` |
| Budgets and policy | An unknown budget or policy pack was ignored; a budgeted parent's children started with fresh budgets | Refused on the record (`QUOTA_EXCEEDED`, `API_REJECTED`); a child inherits its parent's remaining grant | `TestScheduler` |
| Effects | An effect that raised crashed the agent loop; a fenced effect that might have fired was run again | `Effector.execute` is total (a raised effect is a receipt); a fenced effect that raised, or whose durable commit has no receipt, is superseded — never re-run | `TestTotalExecutionAndFencing`, `TestLedgerIntegrity` |
| Resume and compaction | Resume state and compaction's snapshot were computed separately, so a compaction could drop a run's `run.started`, its pending approval, or a durable fence commit | One fold (`src/replay.py`) serves both; a journal that is not at rest is never compacted; the archive is fsynced before records are dropped | `TestLedgerIntegrity`, `TestSkills` |
| Skills | Inner steps shared one id, could be restructured by a parameter, and a denied step did not stop the skill | Ids are unique per invocation; parameters substitute strings only; a rejected or malformed step aborts with the reason; resume continues at the right step | `TestSkills` |
| Human approval | A decision file was honoured for whichever intent it was paired with, not the one it answered | An ask file carries the digest of the intent shown; a mismatched or tampered decision executes nothing and is denied on the record | `TestApprovals` |
| Journal integrity | A blank line mid-file cut the journal short; an unterminated tail was appended onto; a concurrent reload could lose unsynced appends; every reader saw the live file only | All four fixed; `ledger.read_history` expands and digest-checks every archive, and every reader uses it | `TestLedgerIntegrity`, `TestIntegratedFindings`, `TestReadersSurviveCompaction` |
| The monitor | A path component ending in a newline was "safe"; an irreversible device command was admitted without a human; an unattended run pre-approved for its intent kind crashed instead of executing | Fixed; the artifact store is read-only for agents, at the monitor and at the effect | `TestMonitorFailsClosed`, `TestEffectorContainment` |
| Effector | A symlink could lead a read or write out of the workspace; an HTTP redirect could leave the granted domains; command output that was not UTF-8 crashed; a timed-out command left its children running; the command environment carried credentials | Fixed each; redirects are checked per hop; a timeout kills the process group | `TestEffectorContainment` |
| Context | A failed or raised effect, a superseded fence and a pending approval were invisible to the model; a claim's first verdict counted even after a human flipped it | Every effect renders; the current verdict governs; an unverified claim is withheld | `TestContextRendering` |
| Verifiers | The LLM judge never ran when enabled; `model.merge` validation disagreed with the effector; a missing artifact still appeared | Fixed | `TestProtocolAndVerifiers` |

### Platform

| Where | What was wrong | What holds now | Pinned by |
|---|---|---|---|
| Dispatch | Two workers could claim one job; *any* claim without a result was requeued, live worker or not; a job id from the queue was used as a file path | A claim is an exclusive create; only claims older than the horizon are requeued; a torn claim is aged by its file; job ids are plain names | `TestDispatchClaimAtomicity`, `TestIntegratedFindings` |
| Fleet | A visiting peer's capability ceiling passed every key but three straight through | Narrowed against the node's explicit `visitor_grants`, or refused on the record | `TestVisitorCapabilityAttenuation` |
| Backup | A restore that failed midway left half a namespace; a manifest entry could name a path outside the backup | Staged, re-verified, swapped; a failed restore changes nothing; every manifest path must stay inside | `TestTransactionalRestore`, `TestIntegratedFindings` |
| Triggers | A new trigger fired on records older than itself; every quiet tick appended a cursor record; after a compaction a trigger went silent and a fired record fired again | Birth is anchored to a record hash; the cursor moves only when there is something new; firings are keyed by content | `TestTriggerCursorDiscipline`, `TestIntegratedFindings` |
| Skill verification | `verify_skill` returned True for any parameterized skill without running it, and otherwise ran it under the skill's *own* declared capabilities | The skill runs through the governed path under the *verifier's* capabilities; denials, errors and unmet expectations mean unverified | `TestVerifySkillGoverned`, `TestIntegratedFindings` |
| Attestation and receipts | An audit export silently dropped archived records; a receipt sealed `BROKEN` on an honestly compacted journal; the external verifier located leaves by a seq that restarts after compaction | Fixed; the bundle declares what it covers | `TestAuditCoversCompaction`, `TestReceiptSeal`, `TestIntegratedFindings` |
| Recovery | Reconciliation requeued work a live worker still held, contradicting fencing | Requeue only stale claims; a requeued non-idempotent effect supersedes | `TestRequeuedDispatchRespectsFencing`, `TestReadersSurviveCompaction` |
| Agents | An agent name was joined into a path that was then deleted recursively | Plain names only, with a containment check | `TestAgentNameTraversal` |
| Garbage collection | A sweep moved nothing; an aliasing name could lose its artifact; the retention purge rewrote its own journal | A committed sweep moves to a recoverable trash; aliases are kept; aging is append-only and refuses a trash that does not verify | `TestGarbageCollector`, `test_m46_retention` |
| Federation | A checksum is computed by the publisher, so it proves integrity, not who sent it | Optional shared-key HMAC; a keyed node refuses unsigned or forged arrivals, and the learning loop signs what it publishes | `TestFederationSigning`, `TestIntegratedFindings` |
| Always-on loop | One failing phase stopped the tick; a retention failure vanished | Phases are isolated and journaled (`watch.error`) | `TestWatchLoop` |
| Plugins | Arbitrary code was loaded without acknowledgement, and a plugin that failed to load vanished | Load only with `trust_plugins=True`; every failure is recorded | `TestPlugins` |

### Operator surface, packaging, evidence

| Where | What was wrong | What holds now | Pinned by |
|---|---|---|---|
| HTTP | Reads needed no token when one was configured; a journal was reachable through the runs directory; an accepted webhook could be replayed; a malformed request was a 500 | Fixed each; errors name only their type | `TestHttpSurface` |
| Model seam | Missing usage counted as zero tokens; a repair retry was free; two env-name schemes, one documented | Estimated usage is flagged; repairs are metered; documented names, legacy accepted | `TestModelSeam` |
| Packaging | The hand-written `py_modules` list had drifted from `src/` | Derived from `src/*.py` at build time | `TestWheelShipsEveryModule` |
| Version | `3.0.0` in the code, `v2026.10.5.12` in the README, `v2026.10.5.1` in the changelog; the "single-sourced" test asserted its own literal | One source (`harness_meta`), and the test holds the README and the changelog's top entry to it | `test_m30_ship.TestPackage` |
| Power cut | The test looked for a duplicate receipt inside *prefixes* of a finished journal — which truncation cannot produce. Nothing was resumed; it could not fail | A real run is cut while the actuator fires and resumed at every byte offset, fires counted across the cut | `test_m51_edge.TestPowerCut` (fails on the old kernel at six offsets) |
| Bare-metal kernel | Its string writer stopped mid-string at the first non-ASCII character (the committed live session's final record is not JSON, under a console line saying "chain verified on metal"); it panicked on a record that did not fit; it silently shortened long input and over-long commands; it admitted paths Python denies; it printed PASS | Writes every UTF-8 string as Python does; refuses what does not fit; rejects input it would shorten; path parity; says what it can vouch for | `TestMetalKernel` (against the committed logs and the kernel's own sources), `tools/host_contract.py` |
| Metal tooling | The live-agent script exited 0 whatever the journal held; the oracle's mirror hand-wrote receipts and never consulted the agent loop; the witness called the malformed record a torn one | Host-side verdicts; the oracle anchors decisions to the real loop; the witness tells torn from malformed | `TestMetalKernel` |
| Dead code | A duplicate `_load`, an unused reverse index, a stray docstring, a duplicated test helper | Removed (with pins) | `TestDeadCodePins` |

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
   LIVE path needs only `HARNESSOS_MODEL_BASE_URL` /
   `HARNESSOS_MODEL_API_KEY` / `HARNESSOS_MODEL_NAME` (the older
   `HARNESSOS_BASE_URL` / `HARNESSOS_API_KEY` / `HARNESSOS_MODEL` are
   still read) and one run — it is an operational act, not missing
   engineering. Retry semantics are intentionally unscriptable against a
   real vendor.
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

Added by the code review — boundaries of the design, and what it could
not verify:

8. **The monitor is not a sandbox.** It decides what a run may ask for.
   An admitted `run_command` runs as a child of this process under its
   OS identity and can read whatever that user can read. The artifact
   store is protected against plain path arguments and symlinks — not
   against a shell, an interpreter, or `cat`. Isolation needs an
   OS-level container around the effector.
9. **Grants are bounded per delegation, not conserved across
   siblings.** Each child inherits its parent's remaining grant at the
   moment it is spawned; children spawned in sequence each get that
   remaining grant.
10. **A federated fact is a hint.** A checksum (and, where a key is
    shared, an HMAC) says who published a fact and that it is intact —
    not that it is true. The believe pipe never verifies a local claim
    from a federated one.
11. **The bare-metal image was not rebuilt after the kernel was
    changed.** The kernel's edits were type-checked with stable Rust
    (the x86-only pieces stubbed in a scratch copy) and its `journal.rs`
    and `monitor.rs` were run against Python by
    `tools/host_contract.py` on the reviewing machine. Building the
    `i686-unknown-none` image needs nightly Rust with `build-std`, and
    running it needs QEMU; neither was available there. The image has
    since been built on both CI runners (limitation 13), but it has not
    been booted into a passing oracle anywhere. So the oracle, the
    power-cut drill (and its `--sweep`), and the live agent have
    **not** been run against the changed kernel. `main.rs` itself — the
    serial reader, the command parser, the finish message — is covered
    only by that type-check. They should be re-run on the rig before any
    metal claim is repeated.
12. **The metal resume does not complete an intent the cut left
    half-done** (a proposal with no decision, an admission with no
    effect): it continues with the next command. The Python kernel
    does complete it (`powercut.powercut_resume_trials`); the port does
    not carry that part of SPEC v3. `metal/tools/powercut.py` reports
    when a cut leaves one, and skips the decision check for that run.
13. **The GitHub workflow ran on a runner for the first time with the
    pull request carrying this release (2026-12-13).** The new
    `kernel-host-contract` job passed on ubuntu and windows, and the
    metal image built with nightly Rust on both; neither had run anywhere
    but the reviewing machine (macOS, Python 3.9). The suite legs did
    not all pass: see 18, 19 and 20.
14. **The suite's two tracked exclusions** (the m29 soak's
    compaction-merge boundary and the m1 wall-clock parallel-speedup
    bound) still run only outside CI.
15. **Trigger firings recorded before this review** name their record by
    a pre-compaction hash. At the first compaction of the system journal
    after upgrading, they rely on the last scan's timestamp to avoid
    firing twice; from then on firings are keyed by content.
16. **Self-review is not external review.** Every fix above was made and
    checked by the same reviewer who found it; the regression tests are
    the evidence, not the reviewer's word.
17. **Thirty-nine published tags sit on a line no branch contains.**
    `v2026.10.5.12` through `v2026.10.5.50` point at four commits from
    2026-10-06, forked from the code before this review: a different
    "Milestone 51" (metrics v2), the readiness probe, the LTS mark and
    one batch commit titled "Milestones 54–65" — about 1,340 lines
    (idempotency keys, dead-letter replay, nested workflows, timeouts,
    budget alerts, model retirement). None of it was reviewed, it
    carries the defects this review fixed in main, and the tag
    `v2026.10.5.12` names different code than the changelog's M51
    entry. Porting it forward or retiring the tags is undecided.
18. **The full suite does not pass on Windows.** Until this release the
    Windows job ran 35 tests (`test_m51_edge`, `test_ledger`); this
    release made it run the whole suite, and on the first run 279 of 659
    tests failed on Python 3.12 and 280 on 3.9. Most of it predates
    the review: a `Ledger` keeps its file handle until `close()`, the
    suite never closes one, and Windows will not delete an open file —
    under a harness that applies that one rule on macOS, 295 of main's
    510 tests and 366 of this tree's 659 end with a journal handle still
    open. The rest: reads in text mode with no encoding decode as cp1252
    there, so a record holding a non-ASCII character (the em dashes in
    `reason` strings, among others) fails its hash when re-read;
    `signal.SIGKILL` does not exist; compaction cannot `os.replace` a
    journal another component holds open. None of it is fixed here. The
    Windows legs are left red rather than skipped or allowed to fail.
19. **A read through a dangling symlink is not withheld on Windows.**
    `test_handle_read_through_a_symlink_is_withheld` finds no denial
    there. The cause is not established: it may be the verdict's path
    comparison under the runner's short-name temp directory, or a real
    gap. The test is left failing rather than skipped.
20. **The metal image boots to silence on CI runners, and the QEMU
    version is not why.** The oracle failed on that first run exactly as
    on main — connect accepted, zero serial bytes — on ubuntu-26.04 with
    QEMU 10.2.1, where the tracked item had blamed 8.2. The image builds
    (limitation 13); whether it runs right is known only on the dev rig.
    In that job a failed oracle step skipped the drill; the two steps now
    run whatever the other did. The drill then failed before booting,
    because its step alone lacked the QEMU path; that is now set for the
    whole job.
