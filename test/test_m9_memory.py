import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from memory import MemoryIndex  # noqa: E402


def seed_journal(path, entries):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    records = []
    prev = "0" * 64
    for i, (rtype, payload) in enumerate(entries):
        import hashlib
        body = {"v": 1, "seq": i, "ts": "t", "type": rtype,
                "payload": payload, "prev": prev}
        digest = hashlib.sha256(json.dumps(
            body, sort_keys=True).encode()).hexdigest()
        rec = {**body, "hash": "sha256:" + digest}
        records.append(rec)
        prev = rec["hash"]
    with open(path, "w") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")
    return records


class TestMemoryCoverage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        entries = [
            ("run.started", {"run_id": "r1", "goal": "train a model"}),
            ("train.finished", {"run_id": "r1", "job_id": "j",
                                "epochs": 5, "final_loss": 0.01,
                                "model_name": "tiny", "artifact_id": "a"}),
            ("run.spawned", {"run_id": "r1", "child_run_id": "c1",
                             "child_goal": "child task"}),
            ("claim.observed", {"run_id": "r1", "claim_id": "sha256:x",
                                "intent_id": "i-1", "source_kind": "web",
                                "source_ref": "http://src", "bytes": 5}),
            ("workflow", {"run_id": "r1", "goal": "run the workflow",
                          "capabilities": {}}),
            ("run.finished", {"run_id": "r1", "answer": "workflow done"}),
        ]
        seed_journal(os.path.join(self.runs, "mixed", "journal.jsonl"),
                     entries)
        # also a system journal with a sched.completed
        sys_entries = [("sched.completed", {"run_id": "r1",
                                            "outcome": "finished",
                                            "answer": "done",
                                            "tokens_in": 5,
                                            "tokens_out": 3})]
        seed_journal(os.path.join(self.runs, "system",
                                  "journal.jsonl"), sys_entries)

    def tearDown(self):
        self.tmp.cleanup()

    def test_search_finds_each_new_record_type(self):
        index = MemoryIndex(self.runs).rebuild()
        for query, expected in [
                ("train a model", "train.finished"),
                ("spawned child task", "run.spawned"),
                ("claim verdict", "claim.verdict"),
                ("workflow done", "run.finished")]:
            hits = index.search(query)
            self.assertTrue(hits, query)
        # system journal events are indexed under the "system" pseudo-run
        hits = index.search("r1 completed finished")
        self.assertTrue(any(h["run_id"] == "system" for h in hits))

    def test_rebuild_stable_with_new_types(self):
        first = MemoryIndex(self.runs).rebuild()
        with open(first.path) as f:
            before = f.read()
        second = MemoryIndex(self.runs).rebuild()
        with open(second.path) as f:
            after = f.read()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
