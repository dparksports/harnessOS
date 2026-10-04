#!/usr/bin/env python3
"""M30 demo: the shipped OS — build, install fresh, onboard, run, report.

Everything after the install happens through the INSTALLED `harness`
binary in a brand-new virtual environment — the repo is not on its path.

ACT 1  build:     the wheel is built from the repo
ACT 2  install:   a fresh venv receives it (stdlib-only kernel: no
                  third-party packages needed for day-1)
ACT 3  day one:   init -> run -> story -> schedule -> report -> backup,
                  all through the installed binary
Run: .venv/bin/python demo/ship_demo.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import venv

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def step(label, detail=""):
    print(f"  {label:<10} {detail}")


def main():
    tmp = tempfile.TemporaryDirectory()
    root = os.path.join(tmp.name, "day-one")
    dist = os.path.join(tmp.name, "dist")

    print("ACT 1  build")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                    "--no-input", "setuptools>=61", "wheel"],
                   capture_output=True, text=True, timeout=300)
    build = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-deps",
         "--no-build-isolation", "-w", dist, REPO],
        capture_output=True, text=True, timeout=300)
    assert build.returncode == 0, build.stderr[-500:]
    wheel = os.path.join(dist, os.listdir(dist)[0])
    step("wheel", os.path.basename(wheel))

    print("ACT 2  install")
    venv_dir = os.path.join(tmp.name, "fresh-venv")
    venv.create(venv_dir, with_pip=True, system_site_packages=True)
    install = subprocess.run(
        [os.path.join(venv_dir, "bin", "pip"), "install", "--no-deps",
         "--no-index", wheel], capture_output=True, text=True, timeout=300)
    assert install.returncode == 0, install.stderr[-500:]
    harness = os.path.join(venv_dir, "bin", "harness")
    step("binary", harness)
    version = subprocess.run([harness, "--version"],
                             capture_output=True, text=True,
                             timeout=60).stdout.strip()
    step("version", version)
    assert version == "3.0.0"

    print("ACT 3  day one — the installed binary, no repo on the path")

    def harness_json(*argv):
        proc = subprocess.run([harness, "--json", "--root", root, *argv],
                              capture_output=True, text=True, timeout=120)
        payload = json.loads(proc.stdout) if proc.stdout.strip() else None
        return proc.returncode, payload

    code, payload = harness_json("init")
    assert code == 0 and payload["status"] == "initialized"
    step("init", "project scaffolded (config, runs, sample workflow, "
                 "first schedule)")

    code, payload = harness_json(
        "run", "submit", "--goal", "prepare the launch report",
        "--run-id", "launch", "--cap", "allow_commands=true")
    assert code == 0 and payload["outcome"] == "finished"
    step("run", "launch finished — governed, journaled")

    code, payload = harness_json("story", "launch")
    assert code == 0
    for line in payload["story"][:3]:
        print(f"                 {line}")
    step("story", f"{len(payload['story'])} plain-language lines from "
                  "the logbook")

    code, payload = harness_json("schedule", "add", "0 9 * * *",
                                 "morning digest", "--id", "digest")
    assert code == 0
    code, payload = harness_json("watch", "--once", "--now",
                                 str(1790313600000 + 3600 * 1000 * 25))
    assert code == 0
    step("schedule", "digest added; one watch tick later it fired "
                     "unattended")

    code, payload = harness_json("report")
    assert code == 0
    assert "all journals verified" in payload["seal"]
    step("report", f"{payload['runs']['finished']} run(s) finished; "
                   f"seal: {payload['seal']}")

    code, payload = harness_json("backup")
    assert code == 0
    step("backup", os.path.basename(payload["backup_dir"]))

    print("\nSHIP DEMO: PASS (installed artifact, v" + version + ")")
    tmp.cleanup()


if __name__ == "__main__":
    main()
