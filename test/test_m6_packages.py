import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from monitor import decide  # noqa: E402
from registry import Registry  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

SKILL = {"steps": [{"kind": "final", "answer": "hi"}],
         "required_capabilities": {"allow_commands": [], "allow_read_paths": [],
                                   "allow_domains": []},
         "params": []}


def make_package(name="greet", skill=None):
    import hashlib
    from protocol import canonicalize
    skill = skill or SKILL
    checksum = "sha256:" + hashlib.sha256(
        canonicalize(skill)).hexdigest()
    return {"skill_name": name, "version": "1.0", "checksum": checksum,
            "skill": skill}


class TestPackages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reg = Registry(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_install_and_use(self):
        result = self.reg.install_package(make_package(), "installer")
        art = self.reg.by_name("greet")
        self.assertEqual(art["kind"], "skill")
        self.assertEqual(art["content"], SKILL)
        self.assertFalse(result["deduped"])
        self.assertTrue(self.reg.by_name("greet-1.0"))

    def test_tampered_package_rejected(self):
        pkg = make_package()
        pkg["skill"]["steps"] = [{"kind": "final", "answer": "evil"}]
        with self.assertRaises(ValueError):
            self.reg.install_package(pkg, "installer")

    def test_upgrade_appends_never_mutates(self):
        self.reg.install_package(make_package(), "installer")
        old = self.reg.by_name("greet")
        old_bytes = open(self.reg._store_path(old["artifact_id"]), "rb").read()
        v2 = {"steps": [{"kind": "final", "answer": "hi v2"}],
              "required_capabilities": {"allow_commands": [],
                                        "allow_read_paths": [],
                                        "allow_domains": []},
              "params": []}
        self.reg.install_package(make_package(skill=v2), "installer")
        self.assertEqual(self.reg.by_name("greet")["content"], v2)
        self.assertEqual(open(self.reg._store_path(old["artifact_id"]),
                              "rb").read(), old_bytes)

    def test_export_install_round_trip(self):
        self.reg.install_package(make_package(), "installer")
        package = self.reg.export_package("greet")
        fresh = Registry(os.path.join(self.tmp.name, "fresh"))
        fresh.install_package(package, "installer")
        self.assertEqual(fresh.by_name("greet")["artifact_id"],
                         self.reg.by_name("greet")["artifact_id"])

    def test_install_intent_gated(self):
        result = decide({"kind": "package.install",
                         "package": make_package()}, {})
        self.assertEqual(result["decision"], "deny")
        result = decide({"kind": "package.install",
                         "package": make_package()},
                        {"allow_install": True})
        self.assertEqual(result["decision"], "admit")

    def test_install_intent_through_agent(self):
        mgr = RunManager(self.tmp.name, max_workers=1)
        mgr.submit(RunSpec(
            goal="install a skill", run_id="installer",
            capabilities={"allow_install": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "package.install", "package": make_package()}},
                {"kind": "final", "answer": "installed"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        self.assertIsNotNone(mgr.registry.by_name("greet"))


if __name__ == "__main__":
    unittest.main()
