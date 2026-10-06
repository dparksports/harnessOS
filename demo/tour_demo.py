#!/usr/bin/env python3
"""M44 demo: the tour — the OS introduces itself.

One command, five stops, a sandbox that cleans up after itself.
Run: .venv/bin/python demo/tour_demo.py
"""
import subprocess
import sys
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    result = subprocess.run(
        [sys.executable, os.path.join(REPO, "src", "harness_cli.py"),
         "tour"],
        capture_output=True, text=True, timeout=300)
    print(result.stdout)
    assert result.returncode == 0, result.stderr[-400:]
    print("TOUR DEMO: PASS")


if __name__ == "__main__":
    main()
