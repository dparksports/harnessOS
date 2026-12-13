# harnessOS Operational Runbook

Every command here goes through the operator console (`harness`, or
`python src/harness_cli.py` from a checkout without an install). The
previous version of this runbook called `src/cli.py backup`, `metrics`
and `compact`; `src/cli.py` is the deprecated audit entry point and has
none of those — the commands failed as written.

`harness` works on the project in the current directory (`--root DIR`
elsewhere) and takes `--json` on every command. Exit codes: 0 ok, 1
usage error, 2 failure.

## Startup

1. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
2. `bash scripts/test.sh` — the full suite (664 tests on the reviewing
   machine; two are tracked as flaky on shared CI runners and are
   excluded there by `tools/ci_suite.py`, which runs 662 and prints
   the list)
3. `python3 demo/three_beats.py` — smoke test
4. `harness init` — a new project: config, `runs/`, a sample workflow,
   a first schedule
5. `harness doctor` — every journal chain (archives included)

## Day to day

```bash
harness run submit --goal "..." --run-id <id> --stub          # placeholder run, does no work
harness run submit --goal "..." --run-id <id> --model provider # HARNESSOS_MODEL_* env
harness run submit --goal "..." --run-id <id> --steps-file steps.json
harness run status <id>                                        # from the journal
harness run resume <id>                                        # after a crash; several ids allowed
harness approvals list
harness approvals decide <run>.<intent>.ask.json --approve     # or --reject
harness schedule add "0 9 * * *" "morning digest" --id morning --stub
harness watch --once                                            # one pass; without --once: a loop
```

A goal alone runs nothing: say where the steps come from.

## Shutdown

No daemon to stop unless `harness watch` or `harness serve` is running;
interrupt them. All state is in files under `runs/`.

## Backup

```bash
harness backup                      # runs/backups/harnessos-backup-latest[-N]
harness restore <backup-dir>        # into this project's runs/, all-or-nothing
```

Run daily. Restore verifies every file's hash before it touches
anything, stages the copy beside the destination, and leaves the
existing `runs/` untouched if anything fails. To verify a backup, point
`--root` at a scratch project and restore there.

## Incident response

1. `harness doctor` and `harness selfcheck` — which journals are
   broken, with the first break each.
2. `harness journal verify` — the system journal; add `journal query`
   to read a run's records, including those a compaction archived.
3. A corrupt journal: do not edit it. `runs/<name>/journal.jsonl`
   is the live chain and `journal.jsonl.archive-N.jsonl` beside it are
   the records a compaction archived (each archive's digest is in the
   snapshot record at the head of the live chain). Restore from the
   latest backup (`harness restore`) and compare with
   `harness story <run>` / `harness receipt <run>`.
4. Approvals stuck: `harness approvals list` shows the pending asks;
   the files are under `runs/approvals/`. A decision executes only the
   intent written in that ask file — a stale or forged file is refused
   on the record.
5. A run that will not resume: `harness receipt <run>` states the
   seal; `harness explain <run> <intent>` says why an intent was decided
   as it was.
6. Degraded node: `harness mode show`; `harness mode set <mode> --cause
   "..."` moves down or up the ladder (normal, partitioned, brownout,
   recovery), and each transition is journaled.

## Monitoring

```bash
harness metrics        # Prometheus text
harness dashboard
harness report         # outcomes, refusals, approvals, tokens, cost, the doctor's seal
harness trace <trace-id>
harness spend
harness budget ls
harness forecast
```

## Compaction

The watch loop's maintenance phase compacts journals at rest by itself
(`auto.auto_compact`). To compact one journal by hand, with no process
holding it open:

```bash
.venv/bin/python -c "import sys; sys.path.insert(0, 'src'); \
  from ledger import compact_journal; print(compact_journal(sys.argv[1], keep_tail=20))" \
  runs/<run_id>/journal.jsonl
```

Compacting a journal that a run is still writing (parked, waiting, or
running) loses that run's place: the live file keeps only the tail and
a snapshot. `harness journal verify` afterwards should still say
`archives: verified`.

## Garbage collection

```bash
harness gc                    # plan only
harness gc --commit           # move unreferenced artifacts to runs/trash/
harness gc --trash            # what is there
harness gc --restore <name>   # put one back
```

Nothing is deleted by a sweep; the retention policy purges the trash
append-only, and refuses to if the trash's own journal does not verify.

## The bare-metal kernel

```bash
python tools/host_contract.py      # the kernel's writer and path decisions vs Python
                                   # stable cargo only: no nightly, no QEMU
```

On the dev rig (nightly Rust with `rust-src`, QEMU):

```bash
cd metal && rustup override set nightly && cargo build --release && cd ..
python tools/oracle.py             # byte-identical journals, decisions anchored to the loop
python metal/tools/powercut.py     # cut, resume, tamper; --sweep N for byte granularity
python metal/tools/live_agent.py   # rehearsal; --live for a real model; exits 1 if the
                                   # journal does not hold up under Python
```
