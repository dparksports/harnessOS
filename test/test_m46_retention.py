"""M46: the retention policy — the OS forgets on purpose."""
import json
import os
import sys
import tempfile
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger  # noqa: E402
from retention import apply_retention  # noqa: E402


class TestRetention(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs, exist_ok=True)
        trash = os.path.join(self.runs, "trash")
        os.makedirs(trash, exist_ok=True)
        ledger = Ledger(os.path.join(trash, "trash.journal.jsonl"))
        ledger.open()
        ledger.append("artifact.trashed", {"name": "old-thing"})
        ledger.append("artifact.trashed", {"name": "new-thing"})
        # forge the first record's timestamp into the past
        lines = open(os.path.join(trash, "trash.journal.jsonl")).readlines()
        old = json.loads(lines[0])
        old["ts"] = "2020-01-01T00:00:00+00:00"
        lines[0] = json.dumps(old, sort_keys=True,
                              separators=(",", ":")) + "\n"
        with open(os.path.join(trash, "trash.journal.jsonl"), "w") as f:
            f.writelines(lines)
        class _PolicyRegistry:
            def all(self, kind):
                return [{"name": "default", "kind": kind,
                         "content": {"trash_age_s": 86400 * 30},
                         "lineage": {"parents": []}}]
        self.registry = _PolicyRegistry()

    def tearDown(self):
        self.tmp.cleanup()

    def test_aged_trash_deleted_recent_kept(self):
        report = apply_retention(self.runs, self.registry, now=time.time())
        self.assertEqual(report["trash_deleted"], 1)
        kept = [json.loads(l) for l in open(
            os.path.join(self.runs, "trash", "trash.journal.jsonl"))
            if l.strip()]
        self.assertEqual([r["payload"]["name"] for r in kept],
                         ["new-thing"])

    def test_no_policy_is_a_noop(self):
        class NoPolicy:
            def all(self, kind):
                return []
        report = apply_retention(self.runs, NoPolicy(), now=time.time())
        self.assertEqual(report["trash_deleted"], 0)


if __name__ == "__main__":
    unittest.main()
