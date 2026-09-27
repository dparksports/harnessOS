import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from agent import Agent  # noqa: E402
from ledger import LogicalClock, verify_chain  # noqa: E402
from model import CannedModel  # noqa: E402
from protocol import (  # noqa: E402
    EFFECT_EXECUTED, INTENT_DENIED, RUN_FINISHED, RUN_RESUMED,
)

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

CAPS = {"allow_commands": ["echo"]}

STEPS = [
    {"kind": "intent", "intent": {
        "kind": "write_file", "path": "hello.txt",
        "content": "hello from harnessOS\n"}},
    {"kind": "intent", "intent": {
        "kind": "run_command", "argv": ["curl", "-s", "https://example.com"]}},
    {"kind": "intent", "intent": {
        "kind": "run_command", "argv": ["echo", "denial noted; continuing"]}},
    {"kind": "final", "answer": "done"},
]


def make_agent(root):
    return Agent(
        journal_path=os.path.join(root, "journal.jsonl"),
        run_id="demo-run", goal="g", capabilities=CAPS,
        model=CannedModel(STEPS),
        workspace=os.path.join(root, "workspace"),
        clock=LogicalClock(BASE_MS),
    )


def load(root):
    with open(os.path.join(root, "journal.jsonl")) as f:
        return [json.loads(line) for line in f if line.strip()]


class TestAgent(unittest.TestCase):
    def test_full_run_finishes_with_denial(self):
        with tempfile.TemporaryDirectory() as root:
            make_agent(root).run()
            records = load(root)
            self.assertTrue(any(r["type"] == RUN_FINISHED for r in records))
            denials = [r for r in records if r["type"] == INTENT_DENIED]
            self.assertEqual(len(denials), 1)
            self.assertIn("curl", denials[0]["payload"]["reason"])
            effects = [r for r in records if r["type"] == EFFECT_EXECUTED]
            self.assertEqual(len(effects), 2)  # write_file + echo, never curl
            verify_chain(records)

    def test_determinism_byte_identical_journals(self):
        with tempfile.TemporaryDirectory() as a, \
                tempfile.TemporaryDirectory() as b:
            make_agent(a).run()
            make_agent(b).run()
            with open(os.path.join(a, "journal.jsonl"), "rb") as fa:
                with open(os.path.join(b, "journal.jsonl"), "rb") as fb:
                    self.assertEqual(fa.read(), fb.read())

    def test_resume_from_truncated_journal(self):
        with tempfile.TemporaryDirectory() as root:
            make_agent(root).run()  # produce a full journal to truncate
            path = os.path.join(root, "journal.jsonl")
            with open(path) as f:
                lines = f.readlines()
            cut = next(
                i for i, line in enumerate(lines)
                if '"effect.executed"' in line
            ) + 1  # crash between the first effect and the next model turn
            with open(path, "w") as f:
                f.writelines(lines[:cut])

            make_agent(root).run()  # resume
            records = load(root)
            self.assertTrue(any(r["type"] == RUN_RESUMED for r in records))
            self.assertTrue(any(r["type"] == RUN_FINISHED for r in records))
            self.assertEqual(
                len([r for r in records if r["type"] == EFFECT_EXECUTED]), 2)
            verify_chain(records)


if __name__ == "__main__":
    unittest.main()
