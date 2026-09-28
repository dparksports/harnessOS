import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from backup import backup_namespace, restore_namespace  # noqa: E402
from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def seed(runs):
    mgr = RunManager(runs, max_workers=1)
    mgr.submit(RunSpec(goal="backup drill", run_id="drill",
                       capabilities={"allow_commands": ["echo"]},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "write_file", "path": "note.txt",
                           "content": "survives the machine"}},
                           {"kind": "final", "answer": "done"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    mgr.registry.register("dataset", "ds", {"rows": [{"x": [1], "y": 2}]},
                          "prep")


class TestBackupRestore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.dest = os.path.join(self.tmp.name, "backups")
        seed(self.runs)

    def tearDown(self):
        self.tmp.cleanup()

    def test_backup_restore_round_trip(self):
        report = backup_namespace(self.runs, self.dest)
        restored_to = os.path.join(self.tmp.name, "restored")
        result = restore_namespace(report["backup_dir"], restored_to)
        self.assertEqual(result["restored"] > 0, True)
        # the run journal is byte-identical
        original = os.path.join(self.runs, "drill", "journal.jsonl")
        restored = os.path.join(restored_to, "drill", "journal.jsonl")
        self.assertEqual(open(original, "rb").read(),
                         open(restored, "rb").read())
        # chains verify in the restored namespace
        from ledger import verify_chain
        verify_chain([json.loads(l) for l in open(restored) if l.strip()])
        # derived cache excluded from backup, noted for rebuild
        self.assertFalse(any("memory-index" in e["path"]
                             for e in json.load(open(os.path.join(
                                 report["backup_dir"],
                                 "MANIFEST.json")))["files"]))

    def test_tampered_backup_aborts_without_touching_dest(self):
        report = backup_namespace(self.runs, self.dest)
        # tamper with a file inside the backup
        target = os.path.join(report["backup_dir"], "drill",
                              "journal.jsonl")
        with open(target, "ab") as f:
            f.write(b'{"v":1,"seq":99,"ts":"t","type":"run.finished",'
                    b'"payload":{},"prev":"0","hash":"0"}\n')
        restored_to = os.path.join(self.tmp.name, "restored")
        with self.assertRaises(ValueError):
            restore_namespace(report["backup_dir"], restored_to)
        self.assertFalse(os.path.exists(restored_to))


if __name__ == "__main__":
    unittest.main()
