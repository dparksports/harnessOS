import hashlib
import hmac
import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from registry import Registry  # noqa: E402

SKILL = {"steps": [{"kind": "final", "answer": "hi"}],
         "required_capabilities": {"allow_commands": [], "allow_read_paths": [],
                                   "allow_domains": []},
         "params": []}


def make_package(name="greet", skill=None):
    from protocol import canonicalize
    skill = skill or SKILL
    checksum = "sha256:" + hashlib.sha256(
        canonicalize(skill)).hexdigest()
    return {"skill_name": name, "version": "1.0", "checksum": checksum,
            "skill": skill}


class TestSigning(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.key = "test-signing-key"

    def tearDown(self):
        self.tmp.cleanup()

    def test_signed_package_installs(self):
        reg = Registry(self.tmp.name, signing_key=self.key)
        from protocol import canonicalize
        package = make_package()
        sig = hmac.new(self.key.encode(),
                       canonicalize({k: v for k, v in package.items()
                                     if k != "signature"}),
                       hashlib.sha256).hexdigest()
        package["signature"] = "hmac:" + sig
        result = reg.install_package(package, "installer")
        self.assertFalse(result["deduped"])
        self.assertIsNotNone(reg.by_name("greet"))

    def test_tampered_signature_rejected(self):
        reg = Registry(self.tmp.name, signing_key=self.key)
        package = make_package()
        package["signature"] = "hmac:deadbeef"
        with self.assertRaises(ValueError):
            reg.install_package(package, "installer")

    def test_absent_signature_rejected_when_signing_enforced(self):
        reg = Registry(self.tmp.name, signing_key=self.key)
        with self.assertRaises(ValueError):
            reg.install_package(make_package(), "installer")

    def test_unsigned_accepted_without_key(self):
        reg = Registry(self.tmp.name)
        result = reg.install_package(make_package(), "installer")
        self.assertFalse(result["deduped"])


def make_package(name="greet", skill=None):
    from protocol import canonicalize
    skill = skill or SKILL
    checksum = "sha256:" + hashlib.sha256(
        canonicalize(skill)).hexdigest()
    return {"skill_name": name, "version": "1.0", "checksum": checksum,
            "skill": skill}


if __name__ == "__main__":
    unittest.main()
