"""M30: the shipped OS — the package installs, the installed script
drives day-1, and a v0.1-era journal upgrades cleanly."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import venv

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock, verify_chain  # noqa: E402

BASE_MS = 1790313600000  # 2026-09-26, for the journal fixtures


class TestPackage(unittest.TestCase):
    """M30-0: the version lives in exactly one place."""

    def test_version_single_sourced(self):
        """The version is read from harness_meta everywhere. This test
        used to assert the literal "3.0.0" — a second copy of the value
        it was checking — while the README said v2026.10.5.12 and the
        changelog v2026.10.5.1: three surfaces, three versions, all
        "passing". It also asserts the release takes the next tag number:
        the repository's tags run to v2026.10.5.51, so a release numbered
        .12 or a "post" on it would sort below releases that exist."""
        from harness_meta import __version__
        self.assertRegex(__version__, r"^\d{4}\.\d+\.\d+(\.\d+)?(\.post\d+)?$")
        # pyproject reads it dynamically (no second version literal)
        with open(os.path.join(REPO, "pyproject.toml")) as f:
            self.assertNotIn('\nversion = "', f.read())
        # the CLI reports it
        import io
        import contextlib
        from harness_cli import main, EXIT_OK
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--version"])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(buf.getvalue().strip(), __version__)
        # and so do the docs: the README's status line and the
        # changelog's TOP entry
        with open(os.path.join(REPO, "README.md"), encoding="utf-8") as f:
            self.assertIn(f"**Status: v{__version__} ", f.read())
        with open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8") as f:
            changelog = f.read()
        top = re.search(r"^## (\S+)", changelog, re.M).group(1)
        self.assertEqual(top, f"v{__version__}")


class TestInstallSmoke(unittest.TestCase):
    """M30-2: build, install into a fresh venv, drive day-1 through the
    INSTALLED harness script.

    Hygiene: nothing is ever installed into the interpreter running
    this suite. The wheel is built with `pip wheel --no-build-isolation`
    (which only READS the ambient build backend), and the wheel itself
    is installed into a throwaway venv created in this test's temp dir.
    That venv deliberately has NO system site packages: day-1 must run
    on the wheel alone (the kernel is stdlib-only; model.py imports
    requests lazily), so a wheel that silently misses modules fails
    here loudly instead of being rescued by the host environment."""

    # the [project] table (PEP 621 metadata) needs setuptools>=61
    MIN_BUILD_SETUPTOOLS = 61

    @classmethod
    def _bin(cls, venv_dir, name):
        """Path to an executable inside a venv, Windows-aware (the
        suite runs there too)."""
        sub = "Scripts" if os.name == "nt" else "bin"
        return os.path.join(venv_dir, sub,
                            name + (".exe" if os.name == "nt" else ""))

    @classmethod
    def _build_interpreter(cls):
        """An interpreter whose setuptools can build this project.

        `pip wheel --no-build-isolation` uses the AMBIENT setuptools, so
        a too-old one would choke on the [project] table. We must not
        upgrade the interpreter running the suite; if that interpreter's
        setuptools predates PEP 621 support, build inside a throwaway
        venv instead (upgrading THAT venv needs the network once — it
        never touches the host)."""
        try:
            import setuptools
            major = int(setuptools.__version__.split(".")[0])
        except (ImportError, ValueError):
            major = 0
        if major >= cls.MIN_BUILD_SETUPTOOLS:
            return sys.executable
        build_venv = os.path.join(cls.tmp.name, "build-venv")
        venv.create(build_venv, with_pip=True)
        upgrade = subprocess.run(
            [cls._bin(build_venv, "python"), "-m", "pip", "install", "-q",
             "--no-input", f"setuptools>={cls.MIN_BUILD_SETUPTOOLS}",
             "wheel"],
            capture_output=True, text=True, timeout=300)
        if upgrade.returncode != 0:
            raise AssertionError(
                f"could not provision a build venv (setuptools "
                f"{setuptools.__version__ if major else 'missing'} here, "
                f">{cls.MIN_BUILD_SETUPTOOLS} needed):\n"
                f"{upgrade.stderr[-800:]}")
        return cls._bin(build_venv, "python")

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        pip_ok = subprocess.run(
            [sys.executable, "-m", "pip", "--version"],
            capture_output=True, text=True, timeout=60)
        if pip_ok.returncode != 0:
            raise unittest.SkipTest(
                f"pip unavailable in {sys.executable}: cannot build or "
                f"install the wheel for the install-smoke test")
        dist = os.path.join(cls.tmp.name, "dist")
        build = subprocess.run(
            [cls._build_interpreter(), "-m", "pip", "wheel", "--no-deps",
             "--no-build-isolation", "-w", dist, REPO],
            capture_output=True, text=True, timeout=600)
        if build.returncode != 0:
            raise AssertionError(f"wheel build failed:\n{build.stderr[-800:]}")
        wheels = [f for f in os.listdir(dist) if f.endswith(".whl")]
        if not wheels:
            raise AssertionError("wheel build produced no wheel")
        cls.wheel = os.path.join(dist, wheels[0])
        cls.venv_dir = os.path.join(cls.tmp.name, "venv")
        venv.create(cls.venv_dir, with_pip=True)
        install = subprocess.run(
            [cls._bin(cls.venv_dir, "python"), "-m", "pip", "install",
             "--no-deps", "--no-index", cls.wheel],
            capture_output=True, text=True, timeout=300)
        if install.returncode != 0:
            raise AssertionError(
                f"install failed:\n{install.stderr[-800:]}")
        cls.harness = cls._bin(cls.venv_dir, "harness")
        if not os.path.exists(cls.harness):
            raise AssertionError(
                f"the installed venv has no harness script at "
                f"{cls.harness}")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _harness(self, *argv):
        proc = subprocess.run([self.harness, "--json", *argv],
                              capture_output=True, text=True, timeout=120)
        payload = json.loads(proc.stdout) if proc.stdout.strip() else None
        return proc.returncode, payload

    def test_installed_script_reports_the_version(self):
        proc = subprocess.run([self.harness, "--version"],
                              capture_output=True, text=True, timeout=30)
        from harness_meta import __version__
        self.assertEqual(proc.stdout.strip(), __version__,
                         f"harness --version failed: {proc.stderr[-400:]}")

    def test_day1_flow_through_installed_script(self):
        root = os.path.join(self.tmp.name, "project")
        code, payload = self._harness("--root", root, "init")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "initialized")
        code, payload = self._harness(
            "--root", root, "run", "submit", "--goal", "installed day one",
            "--run-id", "d1", "--stub")
        self.assertEqual(code, 0)
        self.assertEqual(payload["outcome"], "finished")
        code, payload = self._harness("--root", root, "receipt", "d1")
        self.assertEqual(code, 0)
        self.assertIn("verified", payload["seal"])
        code, payload = self._harness("--root", root, "report")
        self.assertEqual(code, 0)
        self.assertIn("all journals verified", payload["seal"])
        code, payload = self._harness(
            "--root", root, "schedule", "add", "0 9 * * *", "morning",
            "--id", "m1", "--stub")
        self.assertEqual(code, 0)
        code, payload = self._harness("--root", root, "schedule", "ls")
        self.assertIn("m1", payload["schedules"])


class TestUpgradePath(unittest.TestCase):
    """M30-3: a v0.1-era journal migrates cleanly under the registered
    release table; current journals are untouched."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def _old_era_journal(self):
        """A v0.1-era journal: model.turns WITHOUT usage metering (the
        field backfill-usage exists to add)."""
        from ledger import Ledger, GENESIS_PREV, record_hash
        path = os.path.join(self.runs, "old.journal.jsonl")
        os.makedirs(self.runs, exist_ok=True)
        ledger = Ledger(path, clock=LogicalClock(BASE_MS))
        ledger.open()
        prev = GENESIS_PREV
        for i in range(5):
            record = {"v": 1, "seq": i, "ts": ledger.clock(),
                      "type": "model.turn",
                      "payload": {"run_id": "old-run", "index": i,
                                  "response": {"kind": "final",
                                               "answer": f"old {i}"},
                                  "context": "c" * 40},
                      "prev": prev}
            record["hash"] = record_hash(record)
            with open(path, "a") as f:
                f.write(json.dumps(record, sort_keys=True,
                                   separators=(",", ":")) + "\n")
            prev = record["hash"]
        ledger.close()
        return path

    def test_v0_1_journal_upgrades_and_verifies(self):
        from migrations import migrate_journal
        from ledger import verify_chain
        path = self._old_era_journal()
        with open(path) as f:
            before = [json.loads(line) for line in f if line.strip()]
        self.assertTrue(all("usage" not in r["payload"]
                            for r in before))
        report = migrate_journal(path)
        self.assertGreater(report["changed_records"], 0)
        with open(path) as f:
            after = [json.loads(line) for line in f if line.strip()]
        verify_chain(after)  # the upgraded chain is whole
        self.assertTrue(all("usage" in r["payload"] for r in after
                            if r["type"] == "model.turn"))
        self.assertTrue(all(
            r["payload"]["usage"].get("usage_estimated")
            for r in after if r["type"] == "model.turn"))
        # the pre-migration bytes were archived
        self.assertTrue(any(
            n.startswith(os.path.basename(path) + ".pre-migrate")
            for n in os.listdir(self.runs)))

    def test_current_journal_is_untouched(self):
        from migrations import migrate_journal
        from ledger import Ledger, verify_chain
        path = os.path.join(self.runs, "current.journal.jsonl")
        ledger = Ledger(path, clock=LogicalClock(BASE_MS))
        ledger.open()
        for i in range(3):
            ledger.append("model.turn", {"run_id": "r", "index": i,
                                         "response": {"kind": "final",
                                                      "answer": "x"},
                                         "context": "c",
                                         "usage": {"input_tokens": 5,
                                                   "output_tokens": 2}})
        ledger.close()
        report = migrate_journal(path)
        # nothing NEEDED changing: zero records transformed (the
        # JOURNAL_MIGRATED marker is appended, per the idempotency design)
        self.assertEqual(report["changed_records"], 0)
        # and a second run is a byte-level no-op
        before = open(path).read()
        migrate_journal(path)
        self.assertEqual(open(path).read(), before)
        verify_chain([json.loads(l) for l in open(path) if l.strip()])

    def test_release_table_names_the_transforms(self):
        from migrations import migrations_since, RELEASE_MIGRATIONS
        self.assertIn(["backfill-usage"],
                      [m["migrations"] for m in RELEASE_MIGRATIONS])
        # a journal from before v0.2.0 needs backfill-usage
        self.assertEqual(migrations_since("v0.1.0"), ["backfill-usage"])
        # a journal from v0.2.0 onward needs nothing pending
        self.assertEqual(migrations_since("v0.2.0"), [])


if __name__ == "__main__":
    unittest.main()
