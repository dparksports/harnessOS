# Changelog

Reconstructed from the build journal (`PROGRESS.md`). The release
discipline is at the bottom.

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
