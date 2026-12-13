"""M46: the retention policy — the OS forgets on purpose."""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock  # noqa: E402
from retention import apply_retention  # noqa: E402

OLD_MS = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
RECENT_MS = int(datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp()
                * 1000)
NOW_MS = int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp() * 1000)


class TestRetention(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs, exist_ok=True)
        self.trash = os.path.join(self.runs, "trash")
        os.makedirs(self.trash, exist_ok=True)
        self.journal = os.path.join(self.trash, "trash.journal.jsonl")
        # two trash entries, dated by the clock they were written with
        # (the record's own ts is never edited after the fact)
        old = Ledger(self.journal, clock=LogicalClock(OLD_MS))
        old.open()
        old.append("artifact.trashed", {"name": "old-thing",
                                        "file": "old-thing.json"})
        old.close()
        new = Ledger(self.journal, clock=LogicalClock(RECENT_MS))
        new.open()
        new.append("artifact.trashed", {"name": "new-thing",
                                        "file": "new-thing.json"})
        new.close()
        for name in ("old-thing.json", "new-thing.json"):
            with open(os.path.join(self.trash, name), "w") as f:
                f.write("{}")

        class _PolicyRegistry:
            def all(self, kind):
                return [{"name": "default", "kind": kind,
                         "content": {"trash_age_s": 86400 * 30},
                         "lineage": {"parents": []}}]
        self.registry = _PolicyRegistry()

    def tearDown(self):
        self.tmp.cleanup()

    def types(self):
        with open(self.journal) as f:
            return [json.loads(line)["type"] for line in f if line.strip()]

    def test_aged_trash_is_forgotten_by_a_record_recent_kept(self):
        with open(self.journal, "rb") as f:
            before = f.read()
        report = apply_retention(self.runs, self.registry, now=NOW_MS / 1000)
        self.assertEqual(report["trash_purged"], 1)
        self.assertNotIn("trash_error", report)
        # the journal only grew: nothing was edited out of it
        with open(self.journal, "rb") as f:
            after = f.read()
        self.assertTrue(after.startswith(before))
        self.assertEqual(self.types(), ["artifact.trashed",
                                        "artifact.trashed",
                                        "trash.purged"])
        Ledger.verify_file(self.journal)
        # sorted: a directory's listing order belongs to the filesystem
        self.assertEqual(sorted(os.listdir(self.trash)),
                         ["new-thing.json", "trash.journal.jsonl"])

    def test_a_trash_journal_that_does_not_verify_is_not_purged_from(self):
        with open(self.journal) as f:
            lines = f.readlines()
        forged = json.loads(lines[0])
        forged["ts"] = "2020-01-01T00:00:00+00:00"  # edited, not re-signed
        lines[0] = json.dumps(forged, sort_keys=True,
                              separators=(",", ":")) + "\n"
        with open(self.journal, "w") as f:
            f.writelines(lines)
        report = apply_retention(self.runs, self.registry, now=NOW_MS / 1000)
        self.assertEqual(report["trash_purged"], 0)
        self.assertIn("does not verify", report["trash_error"])
        self.assertTrue(os.path.isfile(os.path.join(self.trash,
                                                    "old-thing.json")))

    def test_no_policy_is_a_noop(self):
        class NoPolicy:
            def all(self, kind):
                return []
        report = apply_retention(self.runs, NoPolicy(), now=time.time())
        self.assertEqual(report["trash_purged"], 0)


if __name__ == "__main__":
    unittest.main()
