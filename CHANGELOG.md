# Changelog

Reconstructed from the build journal (`PROGRESS.md`). The release
discipline is at the bottom. The version itself lives in
`src/harness_meta.py`; this file's top entry and the README's status
line are held to it by `test/test_m30_ship.py`.

## v2026.12.27.1 — merge of review-fixes

Merges the `review-fixes` branch (v2026.10.5.52 code-review fixes, CI
workflow updates, and docs corrections) into `main`, consolidates the
README H-series metal timeline (Day 0–15 + post-review note), and
standardizes the Apache 2.0 license notice. No journal migrations.

Verified locally:
- `tools/ci_suite.py`: 662/662 tests PASS (2 tracked exclusions)
- `tools/host_contract.py`: PASS (28 records, 32 paths)
- `tools/metal_verify.py metal/day2-boot.log`: PASS (2 records)

## v2026.10.5.52 — the code-review fixes

Numbering: the repository's tags already run v2026.10.5.1 through
v2026.10.5.51. .12 through .50 — thirty-nine tags — sit on four
commits from 2026-10-06 that no branch contains: a second, different
"Milestone 51" (metrics v2), the readiness probe, the LTS mark, and
one batch commit titled "Milestones 54–65" (idempotency keys,
dead-letter replay, nested workflows, timeouts, budget alerts, model
retirement), which carries .27 through .50. Tag v2026.10.5.12
therefore points at different code than the M51 entry below it. .51
is on main's M51 commit. This release takes the next number rather
than post-releasing over tags that exist. That line has no entries
here and has not been reviewed; whether it is ported forward or
retired is an open decision (docs/AUDIT.md, limitation 17).

An independent review of the codebase found defects in every layer —
the kernel, the platform modules, the operator surface, the packaging,
and the bare-metal kernel. Each is fixed with a regression test that
fails on the code before it: 151 tests across `test_review_kernel.py`,
`test_review_satellite.py` and `test_review_packaging.py`. The register
is `docs/AUDIT.md`. By area:

**Kernel.** Capability delegation is typed and one-directional — a
child run, a fork, a workflow or a visiting peer can never hold more
than its grantor; `allow_spawn` and policy internals are never
delegable; a budgeted parent's children inherit only what is left. The
effector is total (an effect that raises is a receipt); a fenced effect
that may have happened is superseded, never retried. Resume is one fold
(`src/replay.py`), shared with compaction, which now carries the resume
state of what it archives. An approval is bound to the intent it
answers. Skill steps cannot be restructured by their parameters and
stop at a denied step. Every journal reader goes through
`ledger.read_history`, so compaction cannot hide records. An intent
carrying a secret is refused, not redacted.

**Platform.** Dispatch claims are exclusive creates (one worker per
job) and only stale claims are requeued; visiting peers' capabilities
are narrowed against explicit grants or refused on the record; restore
is transactional and a backup manifest cannot name a path outside the
backup; triggers anchor to a record's hash and never re-fire because
of a compaction; skill verification is governed execution, not a
rubber stamp; the LLM judge only downgrades; plugins load only when
acknowledged; an agent name cannot escape the scenario sandbox.

**Operator surface.** Read endpoints need the token when one is
configured; an accepted webhook delivery cannot be replayed; errors
name only their type; `run resume` takes run ids; `mode` is
`show | set`; the source of a run's steps is explicit (`--model`,
`--steps-file` or `--stub`); stories, receipts and reports read
through compaction archives.

**Packaging and CI.** `py_modules` is derived from `src/*.py` (the
hand-written list had drifted); the workflow runs the full suite on
ubuntu and windows × Python 3.9/3.12 through `tools/ci_suite.py`,
which reports un-importable test modules and flags stale exclusions.

**Bare-metal kernel.** The record writer stopped mid-string on any
character outside ASCII — the committed live session's final record is
not JSON, while its console says "chain verified on metal" — and
panicked instead of refusing a record that did not fit. It now writes
every UTF-8 string as Python does, refuses what does not fit, rejects
input it would otherwise shorten, decides every `write_file` path as
Python does, and says what it can vouch for instead of printing PASS.
`tools/host_contract.py` checks the kernel's own `journal.rs` and
`monitor.rs` against Python with stable cargo alone; `tools/oracle.py`
additionally anchors the metal's decisions to the real agent loop.

**Evidence made checkable.** The power-cut test inspected prefixes of a
finished journal for a duplicate that truncation cannot produce — it
could not fail. It now cuts a live run while the actuator fires and
resumes at every byte offset
(`powercut.powercut_resume_trials`), counting fires across the cut.

**The first run on a runner** (the pull request carrying this
release, 2026-12-13) settled some of that and opened a larger item.
The kernel host contract passed on ubuntu and windows, and the metal
image built with nightly Rust on both. The QEMU oracle failed there
exactly as it had on main: the image boots to silence on CI runners,
and the QEMU version is not why. And the full Python suite does not
pass on Windows — that job had been running 35 tests, and of 659 it
fails 279 and 280 (Python 3.12 and 3.9), mostly because a journal
handle stays open until `close()` and Windows will not delete an open
file. Those are recorded, not
fixed: `docs/AUDIT.md`, limitations 13 and 18–20. Still not run: the
oracle and the power-cut drill on the dev rig, and a live agent
session on the changed kernel.

## v2026.10.5.12 — the edge profile (M51)

Fencing (a durable commit before a non-idempotent effect; a resume
supersedes a commit without a receipt), group commit behind a
durability window, grant attenuation, the degradation ladder, typed
devices, compiled egress, self-update as an effect.

## v2026.10.5.11 — the audit export (M50)

`audit_export` — one self-contained bundle for an auditor: the run's
history, the chain verdict, a Merkle root manifest.

## v2026.10.5.10 — the artifact search (M49)

`registry.search` over names, kinds and content.

## v2026.10.5.9 — the dry run (M48)

`dry_run_report` — every intent decided, nothing executed.

## v2026.10.5.8 — the reliable webhook (M47)

Webhook deliveries retry transient failures.

## v2026.10.5.7 — the retention policy (M46)

A `retention` artifact declares what is kept and for how long.

## v2026.10.5.6 — the fair share (M45)

`drain_order` interleaves pending work across owners.

## v2026.10.5.5 — the tour (M44)

`harness tour` — the OS introduces itself in a temporary project.

## v2026.10.5.4 — the workspace diff (M43)

Workspace manifests and `ws_diff` between two runs.

## v2026.10.5.3 — the garbage collector (M42)

`gc_plan` and a sweep that is a dry run unless committed.

## v2026.10.5.2 — the dependency graph (M41)

Lineage as a name-level DAG over the registry: cycles detected,
topological order produced, transitive dependencies and dependents.

## v2026.10.5.1 — the consolidation (M40)

`harness selfcheck` — one command verifying every journal chain, budget
artifacts, and the version; the legacy `harnessos` entry point announces
its successor; the changelog and README catch up with the calendar
release line.

## v2026.10.5 — the conditional engine (M39)

`when` conditions and `foreach` fan-out in workflow manifests, evaluated
at plan time; the journaled `workflow.plan` recording exactly which
steps run and why; pre-run validation of conditions and expansions.
First calendar-versioned release.

## v3.9.0 — the budget economy (M38)

Journal-derived spend; budget artifacts enforced at admission with
numbered denials; trend forecasts labeled as estimates; the money CLI.

## v3.7.0 — the recovery drill (M37)

Component-level reconciliation: fired-but-unfinished schedule and
trigger work replayed exactly once from the ledger; dispatch claims
survive dead peers; lost responses tell the truth via the ledger; the
four-drill recovery demo.

## v3.6.0 — the attestation OS (M36)

Merkle roots over journal segments; inclusion proofs for any record;
self-contained signed manifests; the standalone stdlib-only external
verifier.

## v3.5.0 — the indexed ledger (M35)

Pure query combinator; fingerprint-stamped derived indexes with exact
fallback; the journal query CLI; the 500k-record scale demo.

## v3.4.0 — the observatory (M34)

Trace ids on causal links with transitive inheritance; causal tree
reconstruction across runs and dispatch legs; per-segment latency and
cost attribution; `harness trace`.

## v3.3.0 — the listening OS (M33)

One listener, many workflows; versioned API; per-token rate limits with
journaled rejections; fleet-of-tokens bearer auth; TLS; HMAC-signed
webhooks with replay protection.

## v3.0.0 — the shipped OS (M30)

The OS leaves the repo: installable package with a `harness` console
script, version single-sourced, changelog and semver discipline written
down, per-release migration registration, an install smoke test in the
suite, an upgrade path proven on a v2.8-era journal, and the ship demo
driving day-1 from the installed artifact only.

## v2.9.0 — the assault-proof kernel (M29)

Deterministic journal fuzzing (detected or repaired, never silent,
0 breaches in 300), monitor totality (a decision for every malformed
input shape), fail-closed path validation, cross-writer append
correctness via flock + size-triggered reload (the soak's kernel find),
and the assault gauntlet demo.

## v2.8.0 — the fleet OS (M28)

Node manifests and a peer registry; `fleet.merge` interleaving per-node
chains (verified in place, never rewritten); cross-node dispatch under
the peer's own monitor with a journaled home receipt; `harness fleet
add/status/merge` with broken nodes reported, never hidden.

## v2.7.0 — the readable OS (M27)

Journals as plain-language stories and trust receipts; one-sentence
honest decisions; `harness story/receipt/explain/report`; the story
demo with a printable handout; monitor list-capability normalization.

## v2.6.0 — the certified OS (M26)

Durable trigger cursors; provider models on the operator surface;
journaled run specs for restart-proof resumes; chaos proofing for
provider-backed runs; the certification harness (CERTIFIED with journal
evidence, or an explicit refusal).

## v2.5.0 — the governance pack (M25)

Declarative policy packs as registry artifacts; pack denies/asks win,
admits fall through (defense in depth); vector-gated publication;
journal-driven explain; diffing and the checksum-verified travel bridge.

## v2.4.0 — the operator console (M24)

The unified `harness` CLI (`--json`, exit codes 0/1/2); `harness init`
scaffolding; run/approval commands; observability (story, verify,
doctor, metrics, dashboard); serve, schedule, watch, backup/restore.

## v2.3.0 — the always-on OS (M23)

Journaled cron schedules; journal/file/webhook triggers; durable
waiting across restarts (`run.wait` → `run.parked` → event resume);
unattended fail-closed guards; the WatchLoop.

## v2.2.0 — the living models (M22)

Provider hardening (retries, error taxonomy, cost journaling);
three-mode LLM judge; NumPyTrainer stabilization (found by the
convergence harness); merge-through-gates; env-only credentials with
kernel-wide journal redaction; the dual-mode living demo.

## v2.1.1 — the debt retirement (M21)

Audit register regenerated from code; every open item fixed with a
regression test or waived with rationale — zero open items; server
grant postures; workflow run-id uniqueness; Ledger internal locking;
redelivery visibility; eval dataset pinning.

## v2.1.0 — the grand integration (M20)

One scenario touching every subsystem (15 beats); the integration test;
the performance profile; the security audit (14/14 boundaries denied);
the capability map.

## v2.0.0 — the definitive release (M16)

The platform milestone cut: API surface, webhooks, client library,
plugin architecture, and the social OS, declared v2.

## v1.x — the platform years (M0–M15)

Kernel protocol (monitor + hash-chained ledger), model lifecycle with
eval gates, the believe pipe, platform manifests/packages/endpoints,
the fast path (memoization, tiering, replay), resilience (compaction,
chaos matrix, migrations), 1.0 graduation (LLM verifiers, NumPy
backend, merging), production readiness, federation and scale, the
learning OS, and the self-sustaining maintenance cycle.

# Release discipline

- **major (X.0.0)** — the operator- or trust-visible contract changes:
  new subsystems that change how the OS is driven, or removals.
- **minor (x.Y.0)** — a new milestone's worth of capability, additive
  only: new record types, new commands, new artifacts.
- **patch (x.y.Z)** — defect fixes and hardening with no new surface.
- Every release's journal migrations are registered in
  `src/migrations.py` (`RELEASE_MIGRATIONS`) with their version, so an
  old journal names exactly the transforms it needs.
- Every release: full suite green, every demo PASS, the release demoed
  from the shipped artifact, tagged and pushed.
