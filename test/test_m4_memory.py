import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from memory import MemoryIndex  # noqa: E402


def journal(run_id, goal, answer):
    return [
        {"v": 1, "seq": 0, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "run.started", "payload": {"run_id": run_id, "goal": goal}},
        {"v": 1, "seq": 1, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "effect.executed", "payload": {"run_id": run_id,
         "intent_id": "i-1", "receipt": {"kind": "write_file",
         "path": f"{run_id}-greeting.txt", "bytes_written": 10}}},
        {"v": 1, "seq": 2, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "run.finished", "payload": {"run_id": run_id,
         "answer": answer}},
    ]


class TestMemoryIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs)
        for run_id, answer in (("alpha", "alpha done"), ("beta", "beta done")):
            os.makedirs(os.path.join(self.runs, run_id), exist_ok=True)
            with open(os.path.join(self.runs, run_id, "journal.jsonl"),
                      "w") as f:
                for rec in journal(run_id, f"write the {run_id} greeting",
                                   answer):
                    f.write(json.dumps(rec, sort_keys=True) + "\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_search_ranks_relevant_run_first(self):
        index = MemoryIndex(self.runs).rebuild()
        hits = index.search("alpha greeting")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["run_id"], "alpha")

    def test_rebuild_is_byte_identical(self):
        first = MemoryIndex(self.runs).rebuild()
        with open(first.path) as f:
            a = f.read()
        second = MemoryIndex(self.runs).rebuild()
        with open(second.path) as f:
            b = f.read()
        self.assertEqual(a, b)

    def test_delete_and_rebuild_restores(self):
        index = MemoryIndex(self.runs).rebuild()
        with open(index.path) as f:
            before = f.read()
        os.remove(index.path)
        MemoryIndex(self.runs).rebuild()
        with open(index.path) as f:
            after = f.read()
        self.assertEqual(before, after)

    def test_empty_runs_dir_no_hits(self):
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        index = MemoryIndex(empty).rebuild()
        self.assertEqual(index.search("anything"), [])

    def test_scoring_is_stable(self):
        index = MemoryIndex(self.runs).rebuild()
        self.assertEqual(index.search("greeting"), index.search("greeting"))


if __name__ == "__main__":
    unittest.main()
