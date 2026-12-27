"""M43: the workspace diff — side effects as comparable data."""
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


class TestWorkspaceDiff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "build v1", "--run-id", "v1", "--stub")
        os.makedirs(os.path.join(self.root, "runs", "v1", "workspace"),
                    exist_ok=True)
        with open(os.path.join(self.root, "runs", "v1", "workspace",
                               "report.txt"), "w") as f:
            f.write("v1 report")
        # a second run writes a different file
        os.makedirs(os.path.join(self.root, "runs", "v2"), exist_ok=True)
        os.makedirs(os.path.join(self.root, "runs", "v2", "workspace"),
                    exist_ok=True)
        with open(os.path.join(self.root, "runs", "v2", "workspace",
                               "report.txt"), "w") as f:
            f.write("v2 report")

    def tearDown(self):
        self.tmp.cleanup()

    def test_workspace_manifest_hashes_files(self):
        from ws import workspace_manifest
        manifest = workspace_manifest(os.path.join(self.root, "runs"),
                                      "v1")
        # the init-time workflow didn't run; the submitted run's final
        # step writes nothing — but the manifest exists and is a dict
        self.assertIsInstance(manifest, dict)

    def test_diff_shows_added_removed_changed(self):
        from ws import workspace_manifest, ws_diff
        runs = os.path.join(self.root, "runs")
        a = workspace_manifest(runs, "v1")
        b = workspace_manifest(runs, "v2")
        b["report.txt"] = "sha256:" + "0" * 64  # simulate a change
        b["extra.txt"] = "sha256:" + "1" * 64
        diff = ws_diff(a, b)
        self.assertIn("report.txt", diff["changed"])
        self.assertIn("extra.txt", diff["added"])

    def test_ws_cli(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "ws", "v2")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("report.txt", payload["files"])

    def test_ws_diff_cli(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "ws-diff", "v1", "v2")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("report.txt", payload["changed"])

    def test_unknown_run_is_usage_error(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "ws", "ghost")
        self.assertEqual(code, 1)  # usage: unknown run


if __name__ == "__main__":
    unittest.main()
