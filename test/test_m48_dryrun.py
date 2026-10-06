"""M48: the dry run — what WOULD this run do?"""
import os
import sys
import tempfile
import unittest
import json

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402
from harness_cli import EXIT_OK  # noqa: E402


class TestDryRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        self.steps = os.path.join(self.root, "steps.json")
        with open(self.steps, "w") as f:
            json.dump([
                {"kind": "intent", "intent": {
                    "kind": "write_file", "path": "ok.txt",
                    "content": "x"}},
                {"kind": "intent", "intent": {
                    "kind": "run_command", "argv": ["curl", "x"]}},
                {"kind": "final", "answer": "done"}], f)

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_decides_without_executing(self):
        code, payload = run_cli(
            "--json", "--root", self.root, "run", "submit",
            "--goal", "probe", "--cap", "allow_commands=[]",
            "--steps-file", self.steps, "--dry-run", "--run-id", "dry")
        self.assertEqual(code, EXIT_OK)
        self.assertFalse(payload["would_finish"] is False)
        verdicts = payload["verdicts"]
        self.assertEqual(verdicts[0]["decision"], "admit")
        self.assertEqual(verdicts[1]["decision"], "deny")
        self.assertTrue(payload["would_finish"])
        self.assertIn("estimate", payload["note"])
        # nothing executed
        self.assertFalse(os.path.isfile(os.path.join(
            self.root, "runs", "dry", "journal.jsonl")))
        self.assertFalse(os.path.isfile(os.path.join(
            self.root, "runs", "dry", "workspace", "ok.txt")))

    def test_dry_run_followed_by_real_run(self):
        code, _ = run_cli(
            "--json", "--root", self.root, "run", "submit",
            "--goal", "probe", "--cap", "allow_commands=[]",
            "--steps-file", self.steps, "--dry-run")
        code, payload = run_cli(
            "--json", "--root", self.root, "run", "submit",
            "--goal", "probe", "--cap", "allow_commands=[]",
            "--steps-file", self.steps, "--run-id", "real")
        self.assertEqual(payload["outcome"], "finished")


if __name__ == "__main__":
    unittest.main()
