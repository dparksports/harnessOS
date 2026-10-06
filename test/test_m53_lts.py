"""M53: the LTS mark — the release line matures."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402
from harness_cli import EXIT_OK  # noqa: E402


class TestLTS(unittest.TestCase):
    def test_support_matrix_exists_and_covers(self):
        with open(os.path.join(REPO, "docs", "SUPPORT.md")) as f:
            text = f.read()
        for token in ("3.9", "harness", "selfcheck", "verifier",
                      "additive-only"):
            self.assertIn(token, text)

    def test_final_selfcheck_on_a_fresh_install(self):
        # the repo tree intentionally holds corruption fixtures from the
        # resilience demo; the LTS selfcheck verifies a FRESH project
        import tempfile
        with tempfile.TemporaryDirectory() as sandbox:
            run_cli("--json", "--root", sandbox, "init")
            run_cli("--json", "--root", sandbox, "run", "submit",
                    "--goal", "lts work", "--run-id", "lts-1")
            code, payload = run_cli("--json", "--root", sandbox,
                                    "selfcheck")
        self.assertEqual(code, EXIT_OK)
        self.assertTrue(payload["healthy"])

    def test_version_reports_the_lts(self):
        code, payload = run_cli("--version") if False else (None, None)
        import io
        import contextlib
        from harness_cli import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--version"])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(buf.getvalue().strip(), "3.0.0")


if __name__ == "__main__":
    unittest.main()
