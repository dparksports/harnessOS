"""M50: the audit export — one self-contained bundle per run."""
import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402
from harness_cli import EXIT_OK  # noqa: E402


class TestAuditExport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "audited work", "--run-id", "a1", "--stub")

    def tearDown(self):
        self.tmp.cleanup()

    def test_bundle_contains_records_and_verdict(self):
        from merkle import audit_export
        bundle = audit_export(os.path.join(self.root, "runs"), "a1")
        self.assertTrue(bundle["chain_verified"])
        self.assertGreater(len(bundle["records"]), 0)
        self.assertEqual(bundle["manifest"]["record_count"],
                         len(bundle["records"]))

    def test_bundle_is_externally_verifiable(self):
        # the same logic as tools/verify_attestation.py step 1+2:
        # envelope hash + inclusion proof against the bundle manifest
        from merkle import audit_export, inclusion_proof
        bundle = audit_export(os.path.join(self.root, "runs"), "a1")
        seq = 0
        rec = bundle["records"][seq]
        envelope = {k: v for k, v in rec.items() if k != "hash"}
        import hashlib
        recomputed = hashlib.sha256(json.dumps(
            envelope, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False).encode("utf-8")).hexdigest()
        self.assertEqual(recomputed, rec["hash"])
        proof = inclusion_proof(bundle["records"], seq)
        block = bundle["manifest"]["blocks"][proof["block"]]
        current = bytes.fromhex(rec["hash"])
        pos = seq % bundle["manifest"]["leaf_block_size"]
        for sib in proof["siblings"]:
            sib_b = bytes.fromhex(sib)
            if pos % 2 == 0:
                current = hashlib.sha256(current + sib_b).digest()
            else:
                current = hashlib.sha256(sib_b + current).digest()
            pos //= 2
        self.assertEqual(current.hex(), block["root"])

    def test_cli_audit_export_writes_a_file(self):
        out = os.path.join(self.root, "bundle.json")
        code, payload = run_cli("--json", "--root", self.root,
                                "audit-export", "a1", "--out", out)
        self.assertEqual(code, EXIT_OK)
        bundle = json.load(open(out))
        self.assertTrue(bundle["chain_verified"])

    def test_unknown_run_exits_1(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "audit-export", "ghost")
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
