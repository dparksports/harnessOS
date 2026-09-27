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

**Status: Milestone 0 complete** — the protocol is real, tested, and proven with
a live `kill -9` resume demo. Python 3.9, stdlib only, zero dependencies.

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
python3 -m unittest discover -s test -v   # 25 tests, full suite
python3 demo/three_beats.py               # the three-beat kill -9 demo
python3 src/cli.py replay runs/demo-run/journal.jsonl   # audit trail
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
prompts/           P0–P6: the self-contained prompt chain that built this repo
src/               protocol, ledger, monitor, effector, agent loop, model seam, CLI
test/              25-test suite (chain integrity, decisions, resume, determinism)
demo/              three-beats.py — real SIGKILL, real resume
docs/              infographics (SVG)
```

## Roadmap

![Roadmap](docs/roadmap.svg)

- **M0 (done)** — ledger protocol, monitor, effector, kill-and-resume, audit trail.
- **v0.2** — real model behind the seam; file/shell/fetch tools; pass-by-reference context (artifact store + handles, never raw dumps).
- **v0.3** — concurrency: DAG fan-out, budgets (tokens / GPU-hours), token profiler.
- **v0.4** — the believe pipe: untrusted tool output is a *claim*; verification turns claims into *facts*; quarantine + human approval queue.
- **v0.5** — model subsystem: registry, eval gates, adapter-based fine-tuning (copy-on-write on frozen base models), multi-base composition.

## Design principles

1. **The kernel is a protocol, not a program** — the trusted base is one pure function and one journal.
2. **Everything is journaled** — replay, audit, resume, and determinism all fall out of one decision.
3. **Capabilities, not ambient authority** — an agent can do only what its grant says, and refusals are first-class records.
4. **Effects need a receipt** — nothing side-effecting happens outside the journal.

## License

[Apache License 2.0](LICENSE) — © 2026 Dan Park.
