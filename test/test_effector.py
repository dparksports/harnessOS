import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from effector import Effector  # noqa: E402


class TestEffector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fx = Effector(os.path.join(self.tmp.name, "ws"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_file_receipt_and_bytes(self):
        receipt = self.fx.execute(
            {"kind": "write_file", "path": "hello.txt", "content": "hello\n"},
            "intent-1",
        )
        self.assertEqual(receipt["bytes_written"], 6)
        with open(os.path.join(self.fx.workspace, "hello.txt")) as f:
            self.assertEqual(f.read(), "hello\n")

    def test_run_command_captures_stdout(self):
        receipt = self.fx.execute(
            {"kind": "run_command", "argv": ["echo", "hi"]}, "intent-2",
        )
        self.assertEqual(receipt["exit_code"], 0)
        self.assertIsNone(receipt["stderr_ref"])
        with open(os.path.join(self.fx.workspace, receipt["stdout_ref"])) as f:
            self.assertEqual(f.read().strip(), "hi")

    def test_nonzero_exit_propagates(self):
        receipt = self.fx.execute(
            {"kind": "run_command", "argv": ["false"]}, "intent-3",
        )
        self.assertEqual(receipt["exit_code"], 1)

    def test_spawn_failure_recorded_as_error(self):
        receipt = self.fx.execute(
            {"kind": "run_command", "argv": ["definitely-not-a-real-bin"]},
            "intent-4",
        )
        self.assertIn("error", receipt)
        self.assertNotIn("exit_code", receipt)

    def test_nothing_escapes_workspace(self):
        self.fx.execute(
            {"kind": "write_file", "path": "sub/dir/file.txt", "content": "x"},
            "intent-5",
        )
        self.fx.execute({"kind": "run_command", "argv": ["echo", "x"]}, "intent-6")
        for root, _, files in os.walk(self.tmp.name):
            if "ws" in os.path.relpath(root, self.tmp.name):
                continue
            self.assertEqual(files, [],
                             f"files leaked outside workspace: {root}")


if __name__ == "__main__":
    unittest.main()
