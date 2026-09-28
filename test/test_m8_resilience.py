import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import (compact_journal, verify_chain, ChainError, Ledger,
                    LogicalClock)  # noqa: E402
from protocol import JOURNAL_SNAPSHOT  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def write_records(path, n):
    ledger = Ledger(path, clock=LogicalClock(BASE_MS))
    ledger.open()
    for i in range(n):
        ledger.append("run.started", {"run_id": f"r{i}", "goal": f"g{i}"})
    ledger.close()
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


class TestCompaction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "journal.jsonl")
        write_records(self.path, 100)

    def tearDown(self):
        self.tmp.cleanup()

    def test_compact_to_snapshot_plus_tail(self):
        report = compact_journal(self.path, keep_tail=5)
        self.assertTrue(report["compacted"])
        self.assertEqual(report["archived"], 95)
        with open(self.path) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(recs[0]["type"], JOURNAL_SNAPSHOT)
        self.assertEqual(len(recs), 6)  # snapshot + 5 tail
        verify_chain(recs)
        # archive is itself a verifying chain with the original records
        with open(os.path.join(self.tmp.name, report["archive"])) as f:
            archive = [json.loads(line) for line in f if line.strip()]
        verify_chain(archive)
        self.assertEqual(archive[0]["seq"], 0)
        self.assertEqual(len(archive), 95)

    def test_digest_binds_the_archive(self):
        report = compact_journal(self.path, keep_tail=5)
        archive = report["archive"]
        snap = json.loads(open(self.path).readline())
        # tamper with the archive: the snapshot digest detects it
        tampered = open(archive, "rb").read().replace(b"g50", b"XX", 1)
        if tampered == open(archive, "rb").read():
            self.fail("tamper had no effect")
        import hashlib
        bad_digest = "sha256:" + hashlib.sha256(tampered).hexdigest()
        self.assertNotEqual(snap["payload"]["digest"], bad_digest)
        # and the pristine archive still matches the snapshot digest
        with open(archive, "rb") as f:
            pristine = f.read()
        good_digest = "sha256:" + hashlib.sha256(pristine).hexdigest()
        self.assertEqual(snap["payload"]["digest"], good_digest)

    def test_compact_twice_archives_incrementally(self):
        compact_journal(self.path, keep_tail=10)
        compact_journal(self.path, keep_tail=5)
        with open(self.path) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        self.assertEqual(recs[0]["type"], JOURNAL_SNAPSHOT)
        verify_chain(recs)

    def test_resume_after_compaction(self):
        # a mid-flight run journal compacts, then the run resumes
        led = Ledger(self.path, clock=LogicalClock(BASE_MS))
        led.open()
        led.append("model.turn", {"run_id": "r", "index": 0,
                                  "response": {"kind": "final",
                                               "answer": "x"}})
        led.close()
        compact_journal(self.path, keep_tail=1)
        led2 = Ledger(self.path, clock=LogicalClock(BASE_MS))
        led2.open()
        led2.append("run.finished", {"run_id": "r", "answer": "done"})
        verify_chain(led2.records)
        led2.close()


def report_archive_name(path):
    n = 1
    while os.path.exists(f"{path}.archive-{n}.jsonl"):
        return f"{path}.archive-{n}.jsonl"
    return f"{path}.archive-1.jsonl"


if __name__ == "__main__":
    unittest.main()
