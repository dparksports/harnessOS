import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from monitor import decide  # noqa: E402

CAPS = {"allow_commands": ["echo", "ls", "cat"]}


class TestMonitor(unittest.TestCase):
    def test_table(self):
        cases = [
            # (description, intent, expected decision)
            ("write_file admitted",
             {"kind": "write_file", "path": "hello.txt", "content": "hi"},
             "admit"),
            ("nested relative path admitted",
             {"kind": "write_file", "path": "a/b/c.txt", "content": "hi"},
             "admit"),
            ("absolute path denied",
             {"kind": "write_file", "path": "/etc/passwd", "content": "hi"},
             "deny"),
            ("dotdot escape denied",
             {"kind": "write_file", "path": "../escape.txt", "content": "hi"},
             "deny"),
            ("empty path denied",
             {"kind": "write_file", "path": "", "content": "hi"},
             "deny"),
            ("missing path denied",
             {"kind": "write_file", "content": "hi"},
             "deny"),
            ("allowlisted command admitted",
             {"kind": "run_command", "argv": ["echo", "hi"]},
             "admit"),
            ("non-allowlisted program denied",
             {"kind": "run_command", "argv": ["curl", "-s", "http://x"]},
             "deny"),
            ("empty argv denied",
             {"kind": "run_command", "argv": []},
             "deny"),
            ("non-string argv denied",
             {"kind": "run_command", "argv": ["echo", 42]},
             "deny"),
            ("missing argv denied",
             {"kind": "run_command"},
             "deny"),
            ("unknown intent kind denied",
             {"kind": "send_email", "to": "boss"},
             "deny"),
        ]
        for description, intent, expected in cases:
            with self.subTest(description):
                result = decide(intent, CAPS)
                self.assertEqual(result["decision"], expected)

    def test_admit_carries_capability(self):
        result = decide({"kind": "run_command", "argv": ["echo", "hi"]}, CAPS)
        self.assertEqual(result["capability"], "command:echo")

    def test_write_admit_uses_workspace_root_grant(self):
        result = decide({"kind": "write_file", "path": "x.txt", "content": ""}, CAPS)
        self.assertEqual(result["capability"], "workspace-root")

    def test_monitor_is_pure(self):
        intent = {"kind": "run_command", "argv": ["echo", "hi"]}
        before = dict(CAPS)
        decide(intent, CAPS)
        self.assertEqual(CAPS, before)


if __name__ == "__main__":
    unittest.main()
