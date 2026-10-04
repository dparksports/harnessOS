"""M30: the shipped OS — the package installs, the installed script
drives day-1, and a v0.1-era journal upgrades cleanly."""
import json
import os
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
        from harness_meta import __version__
        self.assertEqual(__version__, "3.0.0")
        # pyproject reads it dynamically (no second version literal)
        with open(os.path.join(REPO, "pyproject.toml")) as f:
            self.assertNotIn('version = "3.', f.read())
        # the CLI reports it
        import io
        import contextlib
        from harness_cli import main, EXIT_OK
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--version"])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(buf.getvalue().strip(), "3.0.0")


class TestInstallSmoke(unittest.TestCase):
    """M30-2: build, install into a fresh venv, drive day-1 through the
    INSTALLED harness script."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        dist = os.path.join(cls.tmp.name, "dist")
        # the build backend needs setuptools>=61 for [project] metadata
        subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                        "--no-input", "setuptools>=61", "wheel"],
                       capture_output=True, text=True, timeout=300)
        build = subprocess.run(
            [sys.executable, "-m", "pip", "wheel", "--no-deps",
             "--no-build-isolation", "-w", dist, REPO],
            capture_output=True, text=True, timeout=300)
        if build.returncode != 0:
            raise AssertionError(f"wheel build failed:\n{build.stderr[-800:]}")
        wheels = [f for f in os.listdir(dist) if f.endswith(".whl")]
        cls.wheel = os.path.join(dist, wheels[0])
        cls.venv_dir = os.path.join(cls.tmp.name, "venv")
        venv.create(cls.venv_dir, with_pip=True,
                    system_site_packages=True)  # numpy/requests from host
        install = subprocess.run(
            [os.path.join(cls.venv_dir, "bin", "pip"), "install",
             "--no-deps", "--no-index", cls.wheel],
            capture_output=True, text=True, timeout=300)
        if install.returncode != 0:
            raise AssertionError(
                f"install failed:\n{install.stderr[-800:]}")
        cls.harness = os.path.join(cls.venv_dir, "bin", "harness")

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
        self.assertEqual(proc.stdout.strip(), "3.0.0")

    def test_day1_flow_through_installed_script(self):
        root = os.path.join(self.tmp.name, "project")
        code, payload = self._harness("--root", root, "init")
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "initialized")
        code, payload = self._harness(
            "--root", root, "run", "submit", "--goal", "installed day one",
            "--run-id", "d1")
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
            "--id", "m1")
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
