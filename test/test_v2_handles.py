import json
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from context import build_context  # noqa: E402
from effector import Effector  # noqa: E402
from protocol import INLINE_LIMIT, PREVIEW_CHARS  # noqa: E402


def make_effector(root):
    return Effector(os.path.join(root, "ws"))


class TestHandles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fx = make_effector(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_run_command_large_stdout_has_ref_and_preview(self):
        big = "A" * (INLINE_LIMIT + 1024)
        receipt = self.fx.execute(
            {"kind": "run_command", "argv": ["echo", big]}, "intent-big")
        self.assertTrue(receipt["stdout_truncated"])
        self.assertEqual(len(receipt["stdout_preview"]), PREVIEW_CHARS)
        with open(os.path.join(self.fx.workspace, receipt["stdout_ref"])) as f:
            self.assertEqual(f.read().strip(), big)

    def test_read_file_large_becomes_handle(self):
        body = "B" * (INLINE_LIMIT + 512)
        self.fx.execute({"kind": "write_file", "path": "big.txt",
                         "content": body}, "intent-w")
        receipt = self.fx.execute({"kind": "read_file", "path": "big.txt"},
                                  "intent-r")
        self.assertTrue(receipt["truncated"])
        self.assertEqual(receipt["bytes"], len(body))
        self.assertEqual(receipt["preview"], body[:PREVIEW_CHARS])
        with open(os.path.join(self.fx.workspace, receipt["ref"])) as f:
            self.assertEqual(f.read(), body)
        self.assertNotIn("content", receipt)

    def test_read_file_ranged_stays_inline(self):
        self.fx.execute({"kind": "write_file", "path": "small.txt",
                         "content": "0123456789" * 10}, "intent-w2")
        receipt = self.fx.execute(
            {"kind": "read_file", "path": "small.txt", "offset": 10,
             "length": 10}, "intent-r2")
        self.assertEqual(receipt["content"], "0123456789")
        self.assertEqual(receipt["bytes_read"], 10)
        self.assertNotIn("ref", receipt)

    def test_fetch_large_becomes_handle(self):
        data = ("C" * (INLINE_LIMIT + 100)).encode()
        payload = self.fx._body_payload("intent-f", "fetch", data)
        self.assertTrue(payload["truncated"])
        self.assertEqual(payload["bytes"], len(data))
        with open(os.path.join(self.fx.workspace, payload["ref"]), "rb") as f:
            self.assertEqual(f.read(), data)


class TestContextBudget(unittest.TestCase):
    def _random_journal(self, rng, n):
        records = []
        for i in range(n):
            kind = rng.choice(["write_file", "run_command", "read_file"])
            receipt = {
                "write_file": {"kind": "write_file", "path": f"f{i}.txt",
                               "bytes_written": rng.randrange(10, 4000)},
                "run_command": {"kind": "run_command", "argv": ["echo", "x"],
                                "exit_code": 0},
                "read_file": {"kind": "read_file", "path": f"f{i}.txt",
                              "bytes_read": rng.randrange(10, 9000),
                              "ref": f"artifacts/r{i}.txt",
                              "bytes": rng.randrange(10, 9000),
                              "preview": "p" * rng.randrange(0, 256),
                              "truncated": True},
            }[kind]
            records.append({"v": 1, "seq": i, "ts": "t", "hash": "h" * 64,
                            "prev": "0" * 64,
                            "type": "effect.executed",
                            "payload": {"run_id": "r", "intent_id": f"i-{i}",
                                        "receipt": receipt}})
        return records

    def test_budget_never_exceeded(self):
        rng = random.Random(42)  # seeded: deterministic test
        for trial in range(25):
            records = self._random_journal(rng, rng.randrange(0, 120))
            budget = rng.choice([512, 1024, 8192])
            text = build_context(records, "g", {"allow_commands": ["echo"]},
                                 budget=budget)
            self.assertLessEqual(len(text), budget, f"trial {trial}")

    def test_goal_pinned_first_and_newest_first(self):
        records = self._random_journal(random.Random(7), 6)
        text = build_context(records, "the pinned goal", {}, budget=8192)
        self.assertTrue(text.startswith("[GOAL]\ngoal: the pinned goal\n"))
        first_i, last_i = "i-5", "i-0"
        self.assertLess(text.find(first_i), text.find(last_i))

    def test_denials_enter_context(self):
        records = [{"v": 1, "seq": 0, "ts": "t", "hash": "h" * 64,
                    "prev": "0" * 64, "type": "intent.denied",
                    "payload": {"run_id": "r", "intent_id": "i-1",
                                "reason": "not allowed"}}]
        text = build_context(records, "g", {})
        self.assertIn("DENIED — not allowed", text)


if __name__ == "__main__":
    unittest.main()
