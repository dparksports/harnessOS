import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock, verify_chain  # noqa: E402
from migrations import (MigrationTransformError, migrate_journal)  # noqa: E402
from protocol import MODEL_TURN  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class TestMigrations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "journal.jsonl")
        ledger = Ledger(self.path, clock=LogicalClock(BASE_MS))
        ledger.open()
        # a pre-usage-era journal: model.turns with context but no usage
        ledger.append("run.started", {"run_id": "old", "goal": "g"})
        ledger.append(MODEL_TURN, {"run_id": "old", "index": 0,
                                   "response": {"kind": "final",
                                                "answer": "a"},
                                   "context": "[GOAL]\ng\n[HISTORY]\nh"})
        ledger.append("run.finished", {"run_id": "old", "answer": "a"})
        ledger.close()
        self.pre_bytes = open(self.path, "rb").read()

    def tearDown(self):
        self.tmp.cleanup()

    def test_backfill_migrates_and_is_idempotent(self):
        first = migrate_journal(self.path)
        self.assertEqual(first["applied"], ["backfill-usage"])
        self.assertEqual(first["changed_records"], 1)
        recs = [json.loads(l) for l in open(self.path) if l.strip()]
        usage = recs[1]["payload"]["usage"]
        self.assertTrue(usage["usage_estimated"])
        self.assertGreater(usage["input_tokens"], 0)
        verify_chain(recs)
        second = migrate_journal(self.path)
        self.assertEqual(second["changed_records"], 0)

    def test_archive_preserves_pre_migration_bytes(self):
        migrate_journal(self.path)
        archive = self.path + ".pre-migrate.jsonl"
        self.assertTrue(os.path.exists(archive))
        self.assertEqual(open(archive, "rb").read(), self.pre_bytes)

    def test_dry_run_writes_nothing(self):
        report = migrate_journal(self.path, dry_run=True)
        self.assertTrue(report["dry_run"])
        self.assertEqual(open(self.path, "rb").read(), self.pre_bytes)

    def test_non_additive_transform_rejected(self):
        def dropper(record):
            return {k: v for k, v in record.items() if k != "ts"}

        with self.assertRaises(MigrationTransformError):
            migrate_journal(self.path,
                            migrations=[{"name": "dropper",
                                         "transform": dropper}])
        # the journal is untouched
        self.assertEqual(open(self.path, "rb").read(), self.pre_bytes)


if __name__ == "__main__":
    unittest.main()
