# harnessOS — edge-deployment evaluation

**Status:** companion to [`ARCHITECTURE-REVIEW.md`](ARCHITECTURE-REVIEW.md).
Scored rubric: every criterion gets a verdict (holds / partial / absent)
with evidence, plus the M51 deltas that moved it. SLO bars are per
deployment class — one bar for "the edge" is how edge projects die.

**What changed in M51 (the edge profile, SPEC v3):** ledger portability
(the kernel runs on win32 for the first time), group commit with a
durability window, effect fencing (at-most-once for non-idempotent
effects), budget-based grant attenuation, the degradation ladder, typed
device capabilities with sensors-as-claims, the egress ACL, self-update
as a governed effect, and the evaluation harness itself (exhaustive model
check, byte-granularity power-cut trials, the OS-tax measurement).

---

## 1. Correctness under power loss

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 1.1 | Chain integrity survives crash at every record boundary | **holds** | M8 chaos matrix; `test_m8_*` |
| 1.2 | Chain integrity survives cut at every BYTE offset | **holds (M51)** | `powercut.powercut_trials` with `chain_verifier` — every byte offset of a fenced journal (≈3.2k on the demo's journal) repairs to a chain (`test_m51_edge`). Code-review note: six of those offsets — a complete record with its newline lost — used to leave a journal the kernel appended ONTO, unresumable; fixed (the resume trials below fail on the old kernel for exactly those offsets) |
| 1.3 | Torn multi-byte UTF-8 codepoint repairs | **holds (M51)** | kernel find #3 — `UnicodeDecodeError` was raised instead of repairing; fixed + tested via the byte trials |
| 1.4 | No double execution of physical effects across crash/resume | **holds (M51)** | fencing: `effect.commit` (sync) precedes execution; committed-without-receipt supersedes; `fencing.modelcheck` exhaustively verifies V1–V3 at depths 1–3 (zero violations); **exercised** by `powercut.powercut_resume_trials` — cut while the actuator fires, resumed at every byte offset (2,596), fires counted across the cut: at all 454 offsets where the fence survived and the receipt was lost the resume superseded and did not fire. Until the code review this row rested on a check of journal *prefixes* that could not fail |
| 1.5 | At-least-once for idempotent effects retained | **holds** | v1 resume semantics unchanged for `IDEMPOTENT_KINDS` |

## 2. The trusted base at the edge

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 2.1 | Kernel imports/runs on non-POSIX hosts | **holds (M51)** | `fcntl` optional; suite + demo green on win32 (first time ever — the review's "cannot start" finding is closed); kernel finds #1 (fd leak) and #2 (`O_BINARY` translation) fixed on the way |
| 2.2 | Single-writer contract documented | **holds (M51)** | SPEC v3 Portability; no-op lock valid only under single writer |
| 2.3 | Isolation: effects cannot reach beyond grants | **partial** | monitor (authority) mechanized; egress ACL now compiles the grant into reachability for fetch (M51); **process-level isolation (jails/WASM) remains the open item** — ARCHITECTURE-REVIEW §1.1 row 2 |
| 2.4 | Secret hygiene on untrusted hardware | **partial** | M22 redaction + M36 attestation exist; secure-element key binding is design-only (ADR-0009) |

## 3. Resource fitness

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 3.1 | Durability tax measurable | **holds (M51)** | `os_tax.measure`: 2100–3100 µs/append (fsync) vs 28–50 µs (window, W=50 ms) on the dev host — ~75× |
| 3.2 | Window mode sound with fencing | **holds (M51)** | SPEC v3: window sound only under fencing; enforced by ordering (fencing landed first) |
| 3.3 | Journal growth bounded | **partial** | M8 compaction + M46 retention exist but are opt-in; edge profile requires default-on (ADR-0009 action) |
| 3.4 | Resident memory independent of journal size | **absent** | `Ledger.records` holds every record in memory (review §7); streaming verify is the largest remaining kernel debt |
| 3.5 | Target-SoC numbers (eMMC/SD wear, joules) | **absent** | dev-host numbers only; requires hardware runs — the os_tax harness is ready for them |

## 4. Partition tolerance

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 4.1 | Local-first: monitor/effector never need the cloud | **holds** | all decisions local by construction |
| 4.2 | Degradation is governed, not an error path | **holds (M51)** | mode ladder, journaled `node.mode`, monitor denies suspended kinds with the mode named |
| 4.3 | Offline-delegated authority bounded without wall time | **holds (M51)** | grant attenuation by journal-derived effects/tokens; seq/budget, never clock (clock rollback is dead on arrival) |
| 4.4 | Sync reconciliation over partitions | **partial** | M36 Merkle inclusion proofs exist; conflict semantics for concurrent mode transitions unspecified |
| 4.5 | Sensors treated as untrusted input | **holds (M51)** | sensor claims → believe pipe; plausibility + cross-sensor verify; spoofed reading rejected on the record |

## 5. Physical-effect safety

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 5.1 | Irreversible device effects require human approval | **holds (M51)** | monitor denies irreversible commands; `ask_on` routes to the approval queue; fail-closed default |
| 5.2 | Schema-validated command envelopes | **holds (M51)** | out-of-range param is a DENIAL, not a runtime surprise |
| 5.3 | Device catalog is data, not code | **holds (M51)** | injected as `_devices`; the monitor stays pure |
| 5.4 | Real actuator drivers behind the contract | **absent** | SimBus proves the protocol; I2C/GPIO backends slot behind command/read |

## 6. Update path

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| 6.1 | Self-update is a governed effect with a receipt | **holds (M51)** | `update.apply` gated, fenced, journaled |
| 6.2 | A/B slot with verbatim rollback | **holds (M51)** | `selfupdate.apply_update` / `rollback` |
| 6.3 | Signed images + on-boot migration inside attestation | **partial (design)** | ADR-0009; M8 migrations + M36 attestation are the pieces |

## 7. The OS tax (dev host: win32/NTFS, Python 3.13, M51)

| Measure | Value |
|---|---|
| append, fsync mode | 2100–3112 µs |
| append, window mode (W=50 ms) | 28–50 µs |
| monitor decision (median) | 0.7–0.8 µs |
| journal bytes per record | ≈ 316 B |

Read: the monitor is free; durability is the tax; the window cuts it ~75×
and fencing is what makes the window sound. Flash-wear math: at ≈316
B/effect, 100 k effects/day ≈ 30 MB/day written — retention + compaction
keep the LIVE file bounded, and the wear budget belongs in the per-class
SLO below.

## 8. SLO matrix (per deployment class)

Pass bars are examples to be ratified by an operator; the point is that
they differ per class. All classes share: model check zero violations;
power-cut trials zero violations; chain verify < journal size.

| SLO | Home hub | Industrial gateway | Vehicle node |
|---|---|---|---|
| Resume-to-runnable after power loss | ≤ 30 s | ≤ 10 s | ≤ 2 s |
| Approval latency, local surface | ≤ 5 min | ≤ 1 min | ≤ 10 s (or pre-approved envelopes) |
| Double-fire budget (physical effects) | 0 in 10³ trials | 0 in 10⁴ trials | 0 in 10⁵ trials + model check |
| Journal write budget | ≤ 100 MB/day | ≤ 1 GB/day | ≤ 100 MB/trip |
| Energy per journaled effect | ≤ 1 mJ | ≤ 1 mJ | ≤ 100 µJ |
| Brownout floor | journal-only mode | journal + safety reads | journal + actuator inhibit |

## 9. Known-open items (the honest list)

1. **Process isolation** (2.3) — now has a decided path: the hypervisor
   plane (ADR-0010) — capability grants become device assignment, resume
   becomes checkpoint/restore, egress becomes vSwitch/NIC policy; WASM
   effector class (M54) covers pure compute before the node VM (M55).
2. **Streaming ledger** (3.4) — memory grows with journal bytes.
3. **Retention default-on** (3.3) — policy flip + test.
4. **Real drivers + real power rig** (5.4, 3.5) — SimBus and byte-trials
   simulate; a $20 relay rig and target SoC close the loop.
5. **Windows-host suite caveat** — the full suite now RUNS on win32
   (previously impossible); residual failures there are (a) teardown-time
   file locking (POSIX-invisible) and (b) hosts without the pinned
   `requests` dep. POSIX acceptance runs are unaffected. Counts at M51
   close: 508 tests total, 29 new M51 tests green on win32.

## 10. Verdict

The protocol is edge-shaped: every property that matters at the edge
(attributable authority, replay, crash recovery, at-most-once physical
effects, bounded delegated authority, governed degradation) is a
journal-derived consequence of decisions the OS already made in M0–M8.
What M51 added is the missing physics: flash-honest durability, fencing,
the ladder, devices, egress, self-update — each as protocol, each tested,
each measured. The remaining distance to a shippable edge node is
isolation engineering (item 1) and hardware-in-the-loop numbers (item 4),
not protocol design.
