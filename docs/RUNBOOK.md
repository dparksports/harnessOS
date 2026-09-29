# harnessOS Operational Runbook

## Startup
1. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
2. `bash scripts/test.sh` — verify 226+ tests pass
3. `python3 demo/three_beats.py` — smoke test

## Shutdown
No daemon to stop. All state is in files under `runs/`.

## Backup schedule
```bash
.venv/bin/python src/cli.py backup runs/ /path/to/backups/
```
Run daily. Verify with `restore` into a scratch directory.

## Incident response
1. `cli.py doctor runs/` — identifies corrupted journals
2. If a journal is corrupt: check `.archive-*.jsonl` for the last good state
3. If approvals are stuck: check `runs/approvals/` for pending ask files
4. If the registry is corrupt: restore from backup

## Monitoring
```bash
.venv/bin/python src/cli.py metrics runs/
.venv/bin/python src/cli.py stats runs/
.venv/bin/python src/cli.py doctor runs/
```

## Compact journals (when they grow large)
```bash
.venv/bin/python src/cli.py compact runs/<run_id>/journal.jsonl --keep-tail 20
```
