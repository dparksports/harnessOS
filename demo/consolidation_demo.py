#!/usr/bin/env python3
"""M40 demo: the consolidation — one command verifies the whole OS.

BEAT 1  green:      selfcheck passes on a healthy project
BEAT 2  the truth:  a corrupted journal makes selfcheck fail with exit 2
                    naming the file
BEAT 3  restored:   restore from backup; selfcheck green again
Run: .venv/bin/python demo/consolidation_demo.py
"""
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402
from harness_cli import EXIT_OK, EXIT_FAILURE  # noqa: E402


def main():
    tmp = tempfile.TemporaryDirectory()
    root = tmp.name
    args = ["--json", "--root", root]

    run_cli(*args, "init")
    run_cli(*args, "run", "submit", "--goal", "consolidation work",
            "--run-id", "c1", "--stub")

    # BEAT 1 — green
    code, payload = run_cli(*args, "selfcheck")
    assert code == EXIT_OK and payload["healthy"]
    journals = [c for c in payload["checks"]
                if c["check"] == "journal chains"][0]
    print(f"BEAT 1  green:     selfcheck healthy — {journals['evidence']}")

    # a healthy backup is taken BEFORE anything goes wrong
    code, payload = run_cli(*args, "backup")
    assert code == EXIT_OK
    backup_dir = payload["backup_dir"]

    # BEAT 2 — the truth: corruption is named, not hidden
    sysj = os.path.join(root, "runs", "system.journal.jsonl")
    with open(sysj, "a") as f:
        f.write('{"v": 1, "seq": 999, "bogus": true}\n')
    code, payload = run_cli(*args, "selfcheck")
    assert code == EXIT_FAILURE and not payload["healthy"]
    assert payload["broken"], "the broken journal must be named"
    print(f"BEAT 2  the truth: selfcheck FAILS — "
          f"{payload['broken'][0]['error'][:58]}...")

    # BEAT 3 — restored
    code, payload = run_cli(*args, "restore", backup_dir)
    assert code == EXIT_OK
    code, payload = run_cli(*args, "selfcheck")
    assert code == EXIT_OK and payload["healthy"]
    print("BEAT 3  restored:  selfcheck green again after restore")

    # the legacy entry point announces its successor
    proc = os.popen(
        f"{sys.executable} {os.path.join(REPO, 'src', 'cli.py')} 2>&1 | head -1")
    first_line = proc.read().strip()
    assert "DEPRECATED" in first_line
    print("BEAT 4  lineage:   the legacy entry point announces `harness`")

    print("CONSOLIDATION DEMO: PASS")
    tmp.cleanup()


if __name__ == "__main__":
    main()
