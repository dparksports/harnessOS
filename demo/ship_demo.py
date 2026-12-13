#!/usr/bin/env python3
"""M30 demo: the shipped OS — build, install fresh, onboard, run, report.

Everything after the install happens through the INSTALLED `harness`
binary in a brand-new virtual environment — the repo is not on its path.

ACT 1  build:     the wheel is built from the repo
ACT 2  install:   a fresh venv receives it (stdlib-only kernel: no
                  third-party packages needed for day-1)
ACT 3  day one:   init -> run -> story -> schedule -> report -> backup,
                  all through the installed binary
Hygiene: nothing is installed into the interpreter that runs this
demo. The wheel is built by an interpreter whose setuptools can read the
[project] table — this one if it can, otherwise a throwaway build venv
in the temp dir — and installed into a fresh venv with no site packages
of its own.

Run: .venv/bin/python demo/ship_demo.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import venv

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def step(label, detail=""):
    print(f"  {label:<10} {detail}")


def _bin(venv_dir, name):
    sub = "Scripts" if os.name == "nt" else "bin"
    return os.path.join(venv_dir, sub,
                        name + (".exe" if os.name == "nt" else ""))


def build_interpreter(tmp):
    """An interpreter whose setuptools can build this project. The demo
    used to `pip install setuptools` into whatever ran it."""
    try:
        import setuptools
        major = int(setuptools.__version__.split(".")[0])
    except (ImportError, ValueError):
        major = 0
    if major >= 61:
        return sys.executable
    build_venv = os.path.join(tmp, "build-venv")
    venv.create(build_venv, with_pip=True)
    provision = subprocess.run(
        [_bin(build_venv, "python"), "-m", "pip", "install", "-q",
         "--no-input", "setuptools>=61", "wheel"],
        capture_output=True, text=True, timeout=300)
    assert provision.returncode == 0, provision.stderr[-500:]
    return _bin(build_venv, "python")


def main():
    tmp = tempfile.TemporaryDirectory()
    root = os.path.join(tmp.name, "day-one")
    dist = os.path.join(tmp.name, "dist")

    print("ACT 1  build")
    build = subprocess.run(
        [build_interpreter(tmp.name), "-m", "pip", "wheel", "--no-deps",
         "--no-build-isolation", "-w", dist, REPO],
        capture_output=True, text=True, timeout=300)
    assert build.returncode == 0, build.stderr[-500:]
    wheel = os.path.join(dist, os.listdir(dist)[0])
    step("wheel", os.path.basename(wheel))

    print("ACT 2  install")
    venv_dir = os.path.join(tmp.name, "fresh-venv")
    # no site packages of its own: day one must run on the wheel alone
    venv.create(venv_dir, with_pip=True)
    install = subprocess.run(
        [_bin(venv_dir, "python"), "-m", "pip", "install", "--no-deps",
         "--no-index", wheel], capture_output=True, text=True, timeout=300)
    assert install.returncode == 0, install.stderr[-500:]
    harness = _bin(venv_dir, "harness")
    step("binary", harness)
    version = subprocess.run([harness, "--version"],
                             capture_output=True, text=True,
                             timeout=60).stdout.strip()
    step("version", version)
    # read as text, not imported: after the install this demo keeps the
    # repo off its path on purpose. The installed binary must report the
    # repo's version — the README and the changelog are held to the same
    # value by test_m30_ship.
    with open(os.path.join(REPO, "src", "harness_meta.py"),
              encoding="utf-8") as f:
        expected = re.search(r'__version__ = "([^"]+)"',
                             f.read()).group(1)
    assert version == expected, (version, expected)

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
        "--run-id", "launch", "--cap", "allow_commands=true", "--stub")
    assert code == 0 and payload["outcome"] == "finished"
    step("run", "launch finished — governed, journaled")

    code, payload = harness_json("story", "launch")
    assert code == 0
    for line in payload["story"][:3]:
        print(f"                 {line}")
    step("story", f"{len(payload['story'])} plain-language lines from "
                  "the logbook")

    code, payload = harness_json("schedule", "add", "0 9 * * *",
                                 "morning digest", "--id", "digest",
                                 "--stub")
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
