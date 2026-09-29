import json
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from dispatch import Dispatcher
from federation import Federation
from registry import Registry

SKILL = {"steps": [{"kind": "final", "answer": "hi"}],
         "required_capabilities": {"allow_commands": [], "allow_read_paths": [],
                                   "allow_domains": []},
         "params": []}


class TestFederation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gossip = os.path.join(self.tmp.name, "gossip")
        self.fed_a = Federation(os.path.join(self.tmp.name, "a"),
                                self.gossip, "alpha")
        self.fed_b = Federation(os.path.join(self.tmp.name, "b"),
                                self.gossip, "beta")
        self.reg_a = Registry(os.path.join(self.tmp.name, "a"))
        self.reg_b = Registry(os.path.join(self.tmp.name, "b"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_fact_exchange(self):
        self.reg_a.register("fact", "fact:test:a",
                            {"claim_id": "sha256:abc", "passed": True},
                            created_by="a")
        self.fed_a.publish_fact({"claim_id": "sha256:abc", "passed": True})
        imported = self.fed_b.import_facts(self.reg_b)
        self.assertEqual(imported, 1)
        facts = self.reg_b.all("fact")
        self.assertTrue(any(f["content"].get("claim_id") == "sha256:abc"
                            for f in facts))

    def test_skill_exchange(self):
        self.fed_a.publish_skill("shared-skill", SKILL)
        imported = self.fed_b.import_skills(self.reg_b)
        self.assertEqual(imported, 1)
        self.assertIsNotNone(self.reg_b.by_name("shared-skill"))

    def test_no_duplicate_imports(self):
        self.fed_a.publish_skill("dup", SKILL)
        first = self.fed_b.import_skills(self.reg_b)
        second = self.fed_b.import_skills(self.reg_b)
        self.assertEqual(first, 1)
        self.assertEqual(second, 0)


class TestDispatcher(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dispatch = Dispatcher(os.path.join(self.tmp.name, "dispatch"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_submit_claim_complete(self):
        self.dispatch.submit("job-1", {"model": "small", "epochs": 5})
        job = self.dispatch.claim()
        self.assertIsNotNone(job)
        self.assertEqual(job["job_id"], "job-1")
        self.dispatch.complete("job-1", {"loss": 0.1})
        result = self.dispatch.poll_result("job-1")
        self.assertEqual(result["loss"], 0.1)

    def test_claim_empty_returns_none(self):
        self.assertIsNone(self.dispatch.claim())

    def test_fifo_order(self):
        self.dispatch.submit("a", {})
        self.dispatch.submit("b", {})
        self.dispatch.submit("c", {})
        first = self.dispatch.claim()
        self.assertEqual(first["job_id"], "a")


if __name__ == "__main__":
    unittest.main()
