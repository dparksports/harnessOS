import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import verify_chain  # noqa: E402
from registry import Registry  # noqa: E402

DATASET = {"rows": [{"x": [0.5], "y": 2.0}, {"x": [1.0], "y": 3.0}]}


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reg = Registry(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_dedup_same_content_same_name(self):
        first = self.reg.register("dataset", "ds-base", DATASET, "run-1")
        second = self.reg.register("dataset", "ds-base", DATASET, "run-1")
        self.assertEqual(first["artifact_id"], second["artifact_id"])
        self.assertTrue(second["deduped"])
        published = [r for r in self.reg._all_records()
                     if r["type"] == "registry.published"]
        self.assertEqual(len(published), 1)

    def test_one_byte_difference_new_id(self):
        mutated = {"rows": [{"x": [0.5], "y": 2.1}, {"x": [1.0], "y": 3.0}]}
        a = self.reg.register("dataset", "ds-a", DATASET, "run-1")
        b = self.reg.register("dataset", "ds-a", mutated, "run-1")
        self.assertNotEqual(a["artifact_id"], b["artifact_id"])
        self.assertFalse(b["deduped"])

    def test_by_name_returns_latest_and_content_round_trips(self):
        self.reg.register("dataset", "ds", DATASET, "run-1")
        art = self.reg.by_name("ds")
        self.assertEqual(art["content"], DATASET)
        self.assertEqual(art["lineage"]["created_by"], "run-1")
        self.assertEqual(art["lineage"]["parents"], [])

    def test_lineage_and_gate_round_trip(self):
        parent = self.reg.register("model", "base", {"weights": [1]}, "run-1")
        self.reg.register("eval_suite", "s1", {
            "checks": [{"dataset_name": "ds", "max_error": 1.0}]}, "run-1")
        self.reg.register("adapter", "adapt", {"parent_id": parent["artifact_id"]},
                          "run-2", parents=[parent["artifact_id"]],
                          gate={"suite_name": "s1"})
        art = self.reg.by_name("adapt")
        self.assertEqual(art["lineage"]["parents"], [parent["artifact_id"]])
        self.assertEqual(art["gate"], {"suite_name": "s1"})

    def test_all_by_kind(self):
        self.reg.register("dataset", "ds", DATASET, "run-1")
        self.reg.register("model", "m", {"w": 1}, "run-1")
        self.assertEqual(len(self.reg.all("dataset")), 1)
        self.assertEqual(len(self.reg.all("model")), 1)
        self.assertEqual(len(self.reg.all("router")), 0)

    def test_chain_verifies_and_unknown_kind_rejected(self):
        self.reg.register("dataset", "ds", DATASET, "run-1")
        verify_chain(self.reg._all_records())
        with self.assertRaises(ValueError):
            self.reg.register("vibes", "v", {}, "run-1")


if __name__ == "__main__":
    unittest.main()
