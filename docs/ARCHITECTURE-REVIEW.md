# harnessOS — reconstructed architecture and design

**Status of this document:** independent review, not project documentation.
It is reconstructed from the code (55 modules, 10,430 LOC under `src/`) and
the markdown (`SPEC.md`, 8 ADRs, `README`, `AUDIT`, `HANDOFF`, `CAPABILITIES`,
`PROGRESS`, 374 prompt files), because the shipped docs describe the system at
several different points in its history and disagree with each other.

**Companion:** [`EDGE-EVALUATION.md`](EDGE-EVALUATION.md) — the same evidence
scored against edge-deployment criteria.

---

## 1. What this system actually is

Read past the "operating system" framing and harnessOS is one precise thing:

> **A durable, replayable syscall interface for LLM agents** — where "syscall"
> is an *intent*, the syscall gate is a pure function, the syscall log is a
> hash-chained journal, and the kernel-mode half is a single-process effector.

Everything else is composed userland on that interface: scheduler, skills,
workflows, model registry, fleet, governance packs, operator CLI.

The actual invention is not the sandbox, and not the agent loop. It is the
**four-record decision record**:

```
intent.proposed → intent.admitted | intent.denied → effect.executed
```

with `run.started` binding the capability set at the top. That record makes
authority *auditable* rather than merely *enforced*: every effect has a
named grant and a stated reason, every refusal is on the record, and the whole
thing can be replayed after `kill -9`. That property is real, it is
implemented, and it is the reason the project is worth taking seriously.

### 1.1 Two boundaries, conflated

The design contains two different boundaries and the documentation treats them
as one:

| Boundary | What it answers | Mechanised? |
|---|---|---|
| **Authority** | May this run *ask* for this action? | Yes — `monitor.decide()`, pure, total, tested |
| **Isolation** | If the action runs, what can it *reach*? | No — `subprocess.run(argv, cwd=workspace)` under the harness process's own OS identity |

Nearly every security finding in this review, and nearly every edge-fit
problem, lives in the second row. `ADR-0002` states the problem in its Context
("an agent that can run any allowlisted command can still exfiltrate data")
but its Consequences claim "capability escalation is structurally impossible
without a grant", which is only true at the *request* boundary, not at the
*effect* boundary.

### 1.2 Scale of the thing

| Measure | Value |
|---|---|
| Kernel/runtime modules | 55 files, 10,430 LOC, 434 KB source |
| Tests | 90 files, 11,683 LOC, 481 `test_*` methods (test:src ≈ 1.1:1) |
| Demos | 44 files, 5,554 LOC |
| Prompt-chain files | 374 markdown files under `prompts/` |
| Intent kinds | 19 |
| Journal record types | 45 |
| Registry artifact kinds | 23 |
| CLI sub-parser nodes | 51 |
| Third-party runtime deps | `requests` (provider driver, lazy), `numpy` (trainer backend) |

---

## 2. Evidence, and the limits of this review

**Verified by execution (on this machine):**

- every `.py` in `src/`, `test/`, `demo/`, `tools/` parses: `python -m compileall` exit 0 (Python 3.13.15).
- `protocol.py`, `monitor.py`, `context.py` import and run on win32.
- `ledger.py` **does not**: `import fcntl` at `src/ledger.py:8` — the kernel is POSIX-only by construction.
- journal/memory cost measured by constructing a realistic `model.turn` record and sizing it (see §6.3).

**Not verified — and this matters:**

- **The test suite was not run.** `scripts/test.sh` executes `.venv/bin/python -m unittest`; there is no `.venv`, and the suite imports `ledger` (hence `fcntl`) on POSIX paths. On this Windows host the suite cannot start. Every "481 tests" figure below is a *count of test methods*, not a pass result.
- Same for the 44 demos: `demo/three_beats.py` needs `SIGKILL` semantics and `fcntl`.
- No live provider call was made; no fleet, HTTP, or TLS path was exercised.

So: architecture and static properties are reviewed with high confidence;
*runtime claims* are reviewed against the code that would have to produce them,
not against execution logs. Where the project's own docs report a number
(317 tests, 226 tests, "500k records in 100–240 ms"), I mark it as **claimed,
unverified here**.

### 2.1 The documentation is a stratified artifact

The markdown is not one description of one system:

| File | Describes | Drift |
|---|---|---|
| `README.md` | v2026.10.5 / "Milestone 39", 40 milestones designed, 39 shipped | embeds `docs/architecture.svg`, which is an **M0-era diagram** (says "v0.4 (planned) believe pipe", `allow_commands[]` only) |
| `harness_meta.py` | `__version__ = "3.0.0"` | third version scheme |
| `CHANGELOG.md` | top entry `v2026.10.5.1` | fourth |
| `test/test_m30_ship.py` | asserts `__version__ == "3.0.0"` as a literal | the "single-sourced version" test hardcodes the value it is testing |
| `HANDOFF.md` | "v2.4.0 … 317 tests green" | frozen at M24 while the code is at M50 |
| `RUNBOOK.md` | "verify 226+ tests pass" | third test count |
| `AUDIT.md` | "zero open defects" | see §8, rows 9–11 |

`PROGRESS.md` (1,180 lines, 65 KB) is a concatenation of milestone close-outs
with duplicated headings (`# Milestone 0 record (original build journal)`
appears eight times, `## Milestone 7 close-out` twice). It reads as a build
log, not as a specification, and should not be used as one.

**Consequence for a reviewer:** trust `SPEC.md` + code. Treat `README`,
`CAPABILITIES.md` and `HANDOFF.md` as marketing-grade summaries — accurate in
shape, unreliable in detail and currency.

---

## 3. The layer model

![Reconstructed architecture](architecture-review.svg)

Text form, bottom-up. The arrows are *calls*; the journal is written by every
layer above L2 and read back by L5/L8.

```
L8  ASSURANCE & OPS     doctor · metrics · selfcheck · merkle/attestation ·
                        audit-export · gc · deps · trace · backup · retention ·
                        migrations · fuzz/chaos/soak
L7  SURFACE             harness_cli (51 nodes) · server (2 servers) · client ·
                        story/receipt/report (plain language)
L6  ALWAYS-ON           watch loop · schedules · triggers · webhook · dispatch ·
                        fleet (merge/dispatch/reputation/gossip)
L5  ORCHESTRATION       agent loop · scheduler/RunManager · workflows · skills ·
                        memory/recall · distiller · turn cache · tiering ·
                        context assembly · model seam
L4  EFFECT              effector: 19 intent kinds → files, subprocess, HTTP,
                        registry writes, child runs, training jobs
L3  DECISION            monitor.decide() (pure, total) · policy packs ·
                        archspec · verifier chains (believe pipe)
L2  DURABILITY          ledger (append/verify/compact) · registry
                        (content-addressed store + lineage) · artifacts on disk
L1  WIRE PROTOCOL       protocol: envelope · canonicalize · record_hash ·
                        validate_record · redact · claim_id
L0  HOST SUBSTRATE      POSIX FS · flock · fsync · subprocess · urllib ·
                        CPython GIL/threads          ← not mediated by anything
```

| Layer | Modules | Invariant it owns | If it breaks |
|---|---|---|---|
| L1 | `protocol.py` | every record is exactly 7 fields, hash = sha256(canonical(body)) | replay and verification become meaningless |
| L2 | `ledger.py`, `registry.py` | append-only, dense `seq`, `prev` linkage, fsync before return; artifact id = content hash | audit, resume, lineage, dedupe all collapse together |
| L3 | `monitor.py`, `policy.py`, `archspec.py`, `verifiers.py` | total pure decision; pack deny/ask wins, pack admit never grants; quarantine by default | authority becomes unverifiable |
| L4 | `effector.py` | executes only what L3 admitted; never reads capabilities | the decision layer becomes advisory |
| L5 | `agent.py`, `scheduler.py`, `context.py`, `model.py` | decision before effect; context ≤ budget; resume reprocesses dangling work | runs hang, double-execute, or leak context |
| L6 | `watch.py`, `schedules.py`, `triggers.py`, `fleet.py` | every firing is a journal record; caps frozen at creation; idempotent slots/refs | unattended work becomes unattributable |
| L7 | `harness_cli.py`, `server.py` | nothing bypasses the ledger; `--json`; exit 0/1/2 | operator loses the only truthful view |
| L8 | `merkle.py`, `doctor.py`, `backup.py` | proofs recomputable outside the system | audit degrades to trust-me |

### 3.1 The purity boundary is real

From the module scan:

- `monitor.py` imports exactly two local modules: `protocol` and `archspec`. No I/O, no logging, no clock.
- `context.py`, `verifiers.py`, `query.py`, `trace.py`, `spend.py`, `ws.py`, `deps.py`, `distiller.py`, `memory.py`, `profiler.py`, `trainer.py` import **no** local modules — they are pure(-ish) leaves.
- `protocol.py` and `ledger.py` are the hubs: **20 modules each** import them.

That is a genuinely clean dependency shape: one data-format leaf, one storage
leaf, one pure gate, everything else layered. It is the strongest structural
property in the repository and the reason the system is comprehensible at all.

### 3.2 Where the complexity actually lives

| Module | LOC | Local imports |
|---|---|---|
| `harness_cli.py` | 1,144 | 24 |
| `scheduler.py` | 969 | 10 |
| `agent.py` | 633 | 9 |
| `effector.py` | 473 | 2 |
| `cli.py` (legacy) | 375 | 9 |
| `server.py` | 358 | 4 |
| `monitor.py` | 337 | 2 |

The kernel proper (protocol + ledger + monitor + effector) is ~1,350 LOC. The
orchestration and surface layers are ~4× that. That ratio is normal for an
"OS", but it means **the trusted computing base and the code most likely to
contain the next bug are not the same set**. `scheduler.py` and
`harness_cli.py` are where behaviour accreted milestone by milestone; they are
the review hotspots.

---

## 4. The five contracts

Everything in the repository is downstream of five contracts. Each is stated
in `SPEC.md` (frozen v1) or implied by code, and each has a precise failure
mode.

### C1 — The record contract (frozen, `SPEC.md`)

```
{ v, seq, ts, type, payload, prev, hash }
hash = sha256( canonicalize({v, seq, ts, type, payload, prev}) )
canonicalize = UTF-8 JSON, recursively sorted keys, (",", ":"), ensure_ascii=false
```

- `seq` is dense from 0; `prev` of genesis is 64 zeros; `verify_chain` checks envelope shape, `seq`, `prev`, and recomputes every hash (`src/ledger.py:181`).
- `Ledger.append` takes `flock(LOCK_EX)`, re-derives `seq`/`prev` if the file grew since the last read, writes, `fsync`s, then appends to memory (`src/ledger.py:118-137`).
- `redact()` runs on every payload before hashing (`protocol.py`), so credentials are absent from the chain, not hidden in it.
- Torn tail (crash mid-write) is truncated to the last good offset on open; a mid-file parse error raises `ChainError` and the journal is never appended to.

**Design quality:** high. `O_APPEND` + `flock` + size-triggered reload is the
correct triple for multi-process append on a local POSIX filesystem, and the
comments show each was learned from a specific bug (M3, M6, M21, M29-3).

**Residual gaps:** `os.write`'s return value is ignored (`ledger.py:134`), so a
short write would be `fsync`ed and reported as durable; the directory entry is
never `fsync`ed after `O_CREAT`, so on power loss a journal file that was
appended to may not exist; `flock` is meaningless on FAT/exFAT and undefined
over NFS, which is exactly what edge devices use.

### C2 — The decision contract (`monitor.decide`)

Signature: `decide(intent: dict, capabilities: dict) -> {decision, capability?, reason}`.

Precedence, exactly as implemented:

1. **Policy pack** (`_policy_rules` injected by the scheduler): a `deny` or `ask` rule wins outright; a pack `admit` falls through — a pack may never grant what capabilities do not (`monitor.py:_decide`).
2. **Raw decision**: one branch per intent kind (19 total), each fail-closed.
3. **`ask_on` escalation**: a denied kind listed in `ask_on.intents` becomes `ask`.
4. **Unattended guard**: `ask` on an unattended run becomes `admit` only if the kind is in `ask_preapproved`, else `deny` ("fails closed").
5. **Totality**: the whole body is wrapped — any malformed shape returns `deny`, never raises.

Narrowing rules that make the graph safe:

| Intent | Gate |
|---|---|
| `write_file` | relative, ≤512 chars, safe components only, no `..`/absolute/encoded |
| `read_file`/`list_dir` | workspace-relative, or absolute under `allow_read_paths` |
| `run_command` | `argv[0] ∈ allow_commands` |
| `fetch_url` | http/https, host ∈ `allow_domains`; private/loopback/link-local denied unless explicitly listed |
| `spawn_run` | `allow_spawn`, child lists ⊆ parent lists, `allow_spawn` never inherited |
| `skill.run` | skill ∈ `allow_skills`, its declared requirements ⊆ run's lists |
| `train.*` | `allow_train` + dataset ∈ `allow_datasets` + static spec budget |
| `model.infer` | model access ∈ {`verified`, `creator`} |
| `package.install` | `allow_install` + checksum (+ HMAC when a key is configured) |

**Design quality:** very high as a *policy* artifact. It is testable without
mocks, total by construction, and its reasons are written for humans — the
`story.py` layer literally turns them into sentences.

**Structural limit:** every rule is a string/shape predicate. It can decide
*which program*, never *which syscalls that program makes*. See E2 in the
evaluation.

### C3 — The effect contract (`effector.execute`)

- The effector takes an already-admitted intent; it never consults capabilities (`effector.py:1-10`).
- 19 intent kinds map to: file I/O, one subprocess, one HTTP GET, registry writes, child-run submission, training submission, in-process model math.
- Receipts are data: `{kind, path/argv/url, bytes, exit_code, ref|content, preview}`.
- **Pass-by-reference:** bodies ≤ `INLINE_LIMIT` (2048 B) are inline; larger bodies are written to `workspace/artifacts/` and the receipt carries `{ref, bytes, preview(256), truncated: true}`. The journal keeps the receipt, never the bulk.

**Design quality:** good shape, weak enforcement. `cwd=workspace` plus an argv
allowlist is not a sandbox (§6.2 of the evaluation). The receipt also binds
only `bytes` + a 256-char preview — the referenced artifact body has no hash,
so evidence beyond the preview can be rewritten after the fact.

### C4 — The believe contract (claims → facts)

`fetch_url` bodies and absolute-path `read_file` content are **claims**: they
were not authored by the run. Each gets a content address over
`(source_kind, source_ref, content)` — provenance is part of identity.

```
claim.observed → verifier chain → claim.verdict(verified|rejected|quarantined)
```

- Chains are per source kind: `web → schema_check → size_sanity → spot_reexec`; `file-external → schema_check → size_sanity`.
- Only `verified` claims enter `[FACTS]` in the model context; `quarantined`/`rejected` appear as `content withheld` lines. The journal keeps everything; the asymmetry is in what the model sees (`context.build_context`).
- `verified` claims publish as `fact` artifacts keyed by claim id; other runs get `fact-cache` verification. `rejected` claims publish `rejected-claim` and cannot be laundered by refetching.
- `ask_on.claims` escalates a quarantined claim to the human queue; the decision is journaled (`decision.human`) and re-applied on resume.

**Design quality:** this is the most original part of the system and the least
copyable. Two caveats: `spot_reexec` is a *stability* check (did the source
change?), not a *truth* check; and the LLM judge that was supposed to add a
semantic check is dead code (§8, row 6).

### C5 — The resume contract

State is derived, never stored: `Agent._replay` (`agent.py:577`) folds the
record stream into `{started, finished, model_turns, cumulative_tokens,
trailing_turn, pending_intent, admitted_not_executed}` and then reprocesses
dangling work in a fixed order:

1. `trailing_turn` — a `model.turn` whose response was never acted on: the **journaled response is replayed**, the model is not called again;
2. `pending_intent` — `intent.proposed` with no decision → decide + execute;
3. `admitted_not_executed` — `intent.admitted` with no `effect.executed` → **re-execute** (at-least-once).

`run.resumed` names exactly what it redelivers (`redelivers: [...]`) — an
honest audit trail rather than a silent repeat. `run.parked` is treated as
resolving its `run.wait` intent so a parked run does not re-park.

**Design quality:** correct and unusually honest. It is at-least-once, and the
docs say so. The cost is that every effector must be idempotent-safe — which
`write_file` and `run_command` are not, in general.

---

## 5. Control flows

### 5.1 One turn

```
build_context(records, goal, caps, budget=8192)
  → estimate_tokens(context)          # budget pre-check
  → model.turn(index, context)        # canned step | HTTP /chat/completions
  → journal model.turn{response, context, usage}
  → for each intent in response:
        journal intent.proposed
        decision = decide(intent, caps)
        admit → journal intent.admitted{capability, reason}
                → effector.execute → journal effect.executed{receipt}
        deny  → journal intent.denied{reason}
        ask   → write approvals/<run>.<intent>.ask.json, journal intent.asked,
                journal run.waiting, park
```

Note what is journaled: the **full context text** on every turn (`agent.py:211`),
not a reference to it. That is the single largest cost in the system (§6.3).

### 5.2 Kill and resume

```
run.started … effect.executed(seq 9) … intent.admitted(seq 10)   ← SIGKILL
restart → Ledger.open() → verify_chain → torn tail repaired if needed
        → _replay() → admitted_not_executed = seq 10
        → journal run.resumed{from_seq: 10, redelivers: ["effect:intent-3"]}
        → effector.execute(intent-3) again → effect.executed(seq 12)
        → continue at turn index = 3
```

This is the acceptance criterion of the whole project, and it is genuinely
implemented: replay is a pure fold over records; the model is not re-called for
a turn already journaled; the redelivery is named.

### 5.3 Ask / park / human decision

```
decide() → ask → _file_ask() writes JSON under runs/approvals/
              → journal intent.asked + run.waiting → scheduler outcome "waiting"
operator: harness approvals decide <file> --approve    (rewrites the ask JSON)
resume  : _process_intent sees prior=True → intent.admitted{capability:
          "human-approved"} → effect → decision.human is journaled by the CLI
```

The authority decision is journaled; the *pending* ask is a file, not a record.
That is the clearest example of the state-model split in §6.

### 5.4 Fan-out with narrowing

```
parent (allow_spawn: true, allow_commands:[ls])
  → spawn_run{child_goal, child_capabilities}
  → monitor: child lists ⊆ parent lists AND child.allow_spawn is falsy
  → effector → RunManager.submit_child
       caps.pop("allow_spawn")            # belt
       child run_id = <parent>.child-<intent_id>
       trace_id inherited from parent's run.started
  → journal run.spawned{trace_id, cause_run_id}
```

Depth is effectively 1: children cannot spawn, because the monitor denies it
and the scheduler strips the grant. This is one of the few narrowing rules
that is mechanically enforced end-to-end.

### 5.5 Workflow plans

`run_workflow` intersects the manifest's `capabilities_required` with the
caller's grants (lists: set intersection; bools: `and`), resolves `when` /
`foreach` at plan time, journals `workflow.plan` when the manifest is
conditional, then runs the steps as one governed run with ids
`wf-<step>.<n>`. Output existence is checked after the run; missing outputs
turn the outcome into `failed`.

**Gap:** non-list, non-bool capability values (e.g. `max_train_params`,
`model_access`, `budget`) are copied from the manifest unchecked when the
caller is an operator, and pass through `else: caps[key] = val` even when a
caller is present. The same pattern appears in fleet dispatch, where it is
worse (§7 of the evaluation).

### 5.6 Fleet dispatch (two nodes)

```
node A: fleet.dispatch(peer, goal, steps, ceiling)
        → dispatch.sent journaled → file-queue job
node B: PeerWorker.work_one
        → caps = intersect(ceiling, own grants)     ← broken, see evaluation S4
        → caps["unattended"] = true                 → runs under B's monitor
        → result written to queue
node A: fleet.poll → dispatch.received{outcome, trace_id}
```

Intent is right — the visiting job gets *no more* than the host allows, and is
marked unattended so it fails closed — but the intersection implementation
does not do what the comment says.

---

## 6. State model

### 6.1 Two kinds of state

| Kind | Where | Rebuildable? |
|---|---|---|
| **Source of truth** | `*.journal.jsonl` (run, system, registry, schedules, triggers, fleet) | no — it *is* the truth |
| **Derived** | memory index, spend totals, trace tree, workspace manifest, query index, story/receipt, improvement dashboard | yes — delete and rebuild from journals |
| **Boundary state (neither)** | `runs/approvals/*.ask.json`, `fleet.json`, `node.json`, dispatch queue, `artifact-store/*.json`, workspace files | **no** — and not in any chain |

The third row is the architectural seam nobody documents. Approval requests,
peer registries and dispatch queues are plain files that only become records
when someone acts. A crash between "ask written" and "run.waiting journaled"
is recoverable, but an operator reading only the journal cannot see a pending
ask that was never journaled. `Registry._read_content` (`registry.py:165`)
loads the artifact body by path and **does not re-hash it**, so content
addressing is a naming convention on read, not a check.

### 6.2 Directory layout

```
runs/
  system.journal.jsonl        scheduler's own authority trail
  registry.journal.jsonl      artifact publications (ids + lineage)
  schedules.journal.jsonl     schedule.created/fired/deleted
  triggers.journal.jsonl      trigger.created/fired/cursor
  fleet.json, node.json       node identity and peers
  approvals/                  pending asks (files, not records)
  artifact-store/<id>.json    registry bodies (content-addressed by name only)
  <run_id>/
    journal.jsonl             the run's chain
    workspace/                the only place write_file may write
      artifacts/              pass-by-reference bodies (unhashed)
  projects/<name>/            a namespace is a directory (ADR-0006)
```

### 6.3 Cost model (measured, not estimated)

I built one `model.turn` record with a realistic ~7.9 KB assembled context and
measured it:

| Quantity | Value |
|---|---|
| One `model.turn` record on disk | **8,276 B**, of which **7,865 B (95%) is the context text** |
| Parsed in RAM (deep `sys.getsizeof`) | **10,499 B** — **1.27×** the disk bytes |
| 10-turn run | ≈ 91 KiB journal, ≈ 0.10 MiB resident, ≈ 30 fsyncs |
| 50-turn run | ≈ 414 KiB journal, ≈ 0.50 MiB resident, ≈ 150 fsyncs |
| 200-turn run | ≈ 1.6 MiB journal, ≈ 2.0 MiB resident, ≈ 600 fsyncs |
| `trigger.cursor` at the default 1 s tick | **86,400 records/day, 86,400 fsyncs/day**, ≈ 15 MiB/day |

Three structural consequences:

1. **The context is a function of the journal, and is also stored in the journal.** Every turn re-serialises the whole working set. That is the dominant write cost of the system, and it is pure duplication.
2. **`Ledger` holds every parsed record in `self.records` for the life of the process** (`ledger.py:142` `_load` rebuilds the whole list, `verify_chain` re-hashes all of it on open). Resident memory grows with journal bytes; opening a long-lived journal costs a full hash pass.
3. **Every read path is O(file).** `Registry._all_records` re-reads and re-parses the registry journal on *every* lookup (`registry.py:94`); `by_name` scans it (`:204`); `all_artifacts` is O(n²) because it calls `by_id` per record (`:290`). The agent loop refreshes `skill_required` and `model_access` **every turn** (`agent.py:149`), so per-turn cost grows with the number of published artifacts, not with the work being done.

On a laptop these are rounding errors. On a 1 GB gateway that must run for
months without restart, (2) and (3) are the difference between "works" and
"gets slower every day until the OOM killer".

---

## 7. Coupling and complexity

**Hubs (dependents):** `ledger` 20, `protocol` 20, `scheduler` 11, `model` 5,
`monitor` 4, `registry` 4.

Two hubs at the bottom is the right shape — but it also means the record
format is a global ABI: `protocol.py` changing `ENVELOPE_FIELDS` or the hash
rule breaks 20 modules at once, by design (that is what "frozen" means).

**Leaves:** `protocol`, `context`, `verifiers`, `query`, `trace`, `spend`,
`ws`, `deps`, `distiller`, `memory`, `profiler`, `trainer`, `archspec`,
`retention`, `chaos`, `backup`, `client`, `dispatch`, `webhooks` import no
local modules. Good: these are unit-testable in isolation, and most of the
481 tests live here.

**Cycles:** none detected among `src/` modules at import level. The
`monitor → policy` and `agent → effector → scheduler` edges are late-bound
inside functions (`from policy import ...`), which keeps the import graph
acyclic at the cost of hiding dependencies from static analysis.

**The one structural smell:** `scheduler.py` is both the execution engine and
the policy composer — it injects `_policy_rules`, `model_access`,
`skill_required`, applies grant history, enforces budgets and quotas, and
runs training. That is five responsibilities in 969 lines, and it is why the
capability-intersection bugs in §5.5 and the fleet worker share a shape:
"merge two capability dicts" is re-implemented ad hoc in three places
(`run_workflow`, `PeerWorker.work_one`, `submit_child`) with three different
semantics.

**Recommendation for the codebase itself:** extract one
`caps_intersect(a, b) -> (caps, refusals)` function with an explicit policy
per key type, and route all three call sites through it. It is a ~60-line
change that closes two escalation paths.

---

## 8. Design as claimed vs design as built

This is the table I would put in front of anyone adopting the system.

| # | Claim (source) | Mechanism in code | Verdict | Evidence |
|---|---|---|---|---|
| 1 | "The kernel is a protocol, not a program" (`README`) | Envelope + hash + pure `decide` are indeed small | **Holds at L1–L3**; the TCB is actually protocol + ledger + monitor + effector + **CPython** | `SPEC.md`, `monitor.py` |
| 2 | "Agents never execute anything themselves" (`README`) | Effect only via `effector.execute` after admission | **Holds for intents**; a plugin executes in-process with full authority | `plugins.py:85` |
| 3 | "Capabilities, not ambient authority" (`ADR-0002`) | Positive grants, narrowing, denial records | **Holds as policy; not as isolation.** `subprocess.run(argv, cwd=ws, timeout=10)` inherits the harness's uid, fds, network, filesystem | `effector.py:361` |
| 4 | "Every side effect is journaled" (`README`) | `intent.*` + `effect.executed` with receipt | **Holds for the intent boundary.** Effects inside a subprocess are invisible (only argv/exit/streams are recorded); artifact bodies are unhashed | `effector.py:359-378, 422` |
| 5 | "Any run can be killed and resumed exactly where it left off" (`README`) | replay + redelivery, at-least-once | **Holds, and "exactly" is wrong** — the docs elsewhere correctly say at-least-once. Admitted-but-unexecuted effects re-run | `agent.py:577+`, `SPEC.md` |
| 6 | "LLM judges (env-gated, downgrade-only)" (`CAPABILITIES.md`) | `llm_judge()` implemented and unit-tested | **Not wired.** `CHAINS` is redefined without `llm_judge` (`verifiers.py:57` then `:152`), so no chain ever calls it; tests call the function directly, so the suite stays green | `verifiers.py:152-178`, `test_m22_living.py:144+` |
| 7 | "Byte-identical journals for canned runs" (`README`) | logical clock + fixed ids + sorted JSON | **Holds only for canned runs.** Wall clock otherwise; workflow ids are suffixed on collision by design | `ledger.py:LogicalClock`, `scheduler.py` |
| 8 | "Secrets never enter the journal" (`HANDOFF` gotcha 8) | `redact()` on every append: field-name list + `sk-…`/`Bearer …` regex | **Partially holds.** A key in another shape (`AKIA…`, a JWT, a bearer token without the word Bearer) passes; redaction is a heuristic, not a guarantee | `protocol.py:redact` |
| 9 | "Content-addressed, immutable artifacts" (`ADR-0004`) | id = sha256(kind, content); store write-once | **Naming holds, immutability does not.** `_read_content` never re-hashes; any process with write access to `artifact-store/` can swap a body and keep the id | `registry.py:165` |
| 10 | "Zero open defects" (`AUDIT.md`) | findings register, all closed or waived | **Does not hold.** Ten modules missing from the package (§9.3), dispatch ceiling inverted, LLM verifier unwired, version scheme triplicated | `pyproject.toml`, `fleet.py:231-237` |
| 11 | "The journal is the system of record" (`HANDOFF`) | everything worth knowing is a record | **Holds for decisions/effects; not for all state.** Pending asks, fleet membership, dispatch queue, and artifact bodies live outside the chain | `agent._file_ask`, `fleet.json` |
| 12 | "The security audit: 14 boundaries, all denied" (`CAPABILITIES.md`) | `demo/security_audit.py` probes monitor decisions | **Holds for the policy layer.** It does not probe symlink escape, redirect/DNS SSRF, plugin code, or shell authority — i.e. the isolation layer | `demo/security_audit.py:5-20` |

Rows 6, 9, 10 and 12 are the ones that would surprise an adopter. None of them
is a design flaw; all of them are *verification* flaws — the tests and the
audit check the units, not the wiring.

---

## 9. The extension surface and what it costs

| Extension | Mechanism | Trust cost |
|---|---|---|
| **Policy pack** | registry artifact `{rules, vectors}`; vectors run at publication; deny/ask win | Low — data only, self-tested, cannot grant |
| **Agent artifact** | declarative `{goal_template, capabilities, scenarios}`; deploy runs the scenario suite as real sandboxed runs | Low–medium — proof is behavioural, not formal |
| **Workflow manifest** | declarative steps; coverage check routes literals through the monitor; grant intersection | Medium — scalar caps pass through unchecked |
| **Skill** | macro: inner steps re-enter `propose → decide → effect` | Medium — params substituted by string replace |
| **Verifier** | named function in `VERIFIERS` | Medium — but chains are hardcoded |
| **Plugin** | Python module loaded with `exec_module` into the kernel process | **Full** — arbitrary code in the TCB; the docstring's "capability-scoped" claim is not implemented |
| **New intent kind** | edit `protocol.INTENT_KINDS` + monitor + effector | Full — deliberate kernel change |

The plugin row is the one to fix before any multi-tenant or edge deployment:
`PluginManager.load` (`plugins.py:85`) has no signature check, no manifest, no
sandbox, and no capability scoping, while `AUDIT.md` lists plugins as a shipped
capability. Either implement the declared scoping or document plugins as
"trusted code, equivalent to editing the kernel".

### 9.1 Packaging is incomplete

`pyproject.toml` declares 47 modules; `src/` has 55. Missing from the wheel:

```
agents  deps  fuzz  merkle  query  recovery  retention  spend  trace  ws
```

Those are exactly the M32/M36/M38/M41/M42/M43/M46/M50 surfaces. An installed
`harness` would break on `agents`, `trace`, `spend`, `journal query`,
`audit-export`, `deps`, `gc`, `ws`, `selfcheck` (fuzz import), `recovery`.
`test/test_m30_ship.py` installs into a venv and exercises `init`, `run
submit`, `receipt`, `report`, `schedule` — it never touches the ten missing
modules, so the install smoke stays green. (It also uses `venv/bin/...` paths,
so it is Linux-only.)

---

## 10. What the architecture is genuinely good at

1. **One durable artifact, five derived views.** Because the record stream is total and hash-chained, replay, resume, audit, story, receipt, trace, spend, and workspace diff all become folds over the same data. No second source of truth, no cache invalidation problem, no "which table is right?".
2. **A pure, total decision function.** `decide()` is the best-factored part of the system. It can be exhaustively tested, reasoned about, and reimplemented in another language without reading the rest.
3. **Refusals are first-class.** Denials are journaled with a reason, appear in the context, in the story, in the receipt, and in the metrics. Most agent frameworks cannot answer "what did it try and fail to do?".
4. **At-least-once with honest redelivery.** The system does not pretend to exactly-once; it records what it redoes.
5. **Content addressing + lineage for the model/skill/fact graph.** Artifact ids are hashes; parents are recorded; gates are facts. That is a real supply chain, if a shallow one.
6. **No daemon, no database, no broker.** State is files. On a constrained device that is a feature: backup is `cp`, restore is `cp`, inspection is `cat`, and there is nothing to keep running.

---

## 11. Reading order for a newcomer

1. `SPEC.md` — 150 lines, the only frozen contract.
2. `src/protocol.py` — the wire format in 286 lines.
3. `src/ledger.py` — durability, in 253 lines.
4. `src/monitor.py` — the gate, in 337 lines.
5. `src/agent.py` — the loop and the resume state machine.
6. `src/effector.py` — what "effect" means, concretely.
7. `docs/adr/ADR-0001` … `ADR-0008` — eight short decisions; read them as intent, not as proof.
8. Everything else is composition. `scheduler.py` and `harness_cli.py` are where to look when behaviour surprises you.

Skip on the first pass: `PROGRESS.md` (build log), the 374 prompt files (the
generator, not the generated), and `docs/architecture.svg` (M0-era, stale).
