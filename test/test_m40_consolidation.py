"""M40: the consolidation — one command verifies the whole OS, the
legacy entry point announces its successor, the release line catches up."""
import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402
from harness_cli import EXIT_OK, EXIT_FAILURE  # noqa: E402


class TestSelfcheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "work", "--run-id", "w1", "--stub")

    def tearDown(self):
        self.tmp.cleanup()

    def test_green_on_a_healthy_project(self):
        code, payload = run_cli("--json", "--root", self.root, "selfcheck")
        self.assertEqual(code, EXIT_OK)
        self.assertTrue(payload["healthy"])
        journals = next(c for c in payload["checks"]
                        if c["check"] == "journal chains")
        self.assertIn("verified", journals["evidence"])

    def test_failure_names_the_journal_and_exits_2(self):
        sysj = os.path.join(self.root, "runs", "system.journal.jsonl")
        with open(sysj, "a") as f:
            f.write('{"v": 1, "seq": 999, "bogus": true}\n')
        code, payload = run_cli("--json", "--root", self.root, "selfcheck")
        self.assertEqual(code, EXIT_FAILURE)
        self.assertFalse(payload["healthy"])
        self.assertIn("system.journal.jsonl",
                      payload["broken"][0]["journal"])

    def test_budget_gaps_are_reported(self):
        # a budget artifact with no ceilings is a config gap
        from registry import Registry
        registry = Registry(os.path.join(self.root, "runs"))
        registry.register("budget", "empty", {}, "test")
        code, payload = run_cli("--json", "--root", self.root, "selfcheck")
        self.assertEqual(code, EXIT_FAILURE)
        budgets = next(c for c in payload["checks"]
                       if c["check"] == "budget artifacts")
        self.assertFalse(budgets["passed"])


class TestDeprecation(unittest.TestCase):
    def test_legacy_entry_point_announces_harness(self):
        import subprocess
        proc = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py")],
            capture_output=True, text=True, timeout=60)
        self.assertIn("DEPRECATED", proc.stderr)
        self.assertIn("harness", proc.stderr)


class TestReleaseLine(unittest.TestCase):
    def test_changelog_covers_the_calendar_era(self):
        with open(os.path.join(REPO, "CHANGELOG.md")) as f:
            changelog = f.read()
        for entry in ("v2026.10.5.1", "v2026.10.5", "v3.9.0", "v3.3.0",
                      "v1.x"):
            self.assertIn(entry, changelog)


if __name__ == "__main__":
    unittest.main()
