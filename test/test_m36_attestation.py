"""M36: the attestation OS — Merkle roots, inclusion proofs, signed
manifests, and an external verifier with no OS dependencies."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock  # noqa: E402
from merkle import (attest, verify_attestation, verify_inclusion,  # noqa: E402
                    root_manifest, inclusion_proof)

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class AttestedJournal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs, exist_ok=True)
        path = os.path.join(self.runs, "attested.journal.jsonl")
        ledger = Ledger(path, clock=LogicalClock(BASE_MS))
        ledger.open()
        for i in range(2500):  # 3 blocks at 1024 leaves
            ledger.append("model.turn", {"run_id": f"r{i % 5}",
                                         "index": i,
                                         "body": f"payload {i}"})
        ledger.close()
        self.path = path
        from registry import Registry
        self.registry = Registry(self.runs)
        self.att = attest(path, self.registry, signer_key="auditor-key")
        with open(path) as f:
            self.records = [json.loads(line) for line in f if line.strip()]

    def tearDown(self):
        self.tmp.cleanup()

    def test_manifest_covers_the_journal(self):
        manifest = self.att["manifest"]
        self.assertEqual(manifest["record_count"], 2500)
        self.assertEqual(len(manifest["blocks"]), 3)
        self.assertEqual(manifest["blocks"][-1]["leaves"], 452)
        self.assertTrue(all(len(b["root"]) == 64
                            for b in manifest["blocks"]))

    def test_inclusion_proofs_verify_for_every_block(self):
        manifest = self.att["manifest"]
        for seq in (0, 1, 1023, 1024, 2048, 2499):
            proof = inclusion_proof(self.records, seq)
            block = manifest["blocks"][proof["block"]]
            self.assertTrue(verify_inclusion(
                self.records[seq]["hash"], proof["position"],
                proof["siblings"], block["root"]), f"seq {seq}")
        # and a WRONG root rejects
        proof = inclusion_proof(self.records, 5)
        self.assertFalse(verify_inclusion(
            self.records[5]["hash"], proof["position"],
            proof["siblings"], "f" * 64))

    def test_tampered_record_fails_its_proof(self):
        from merkle import _leaf_hash
        tampered = dict(self.records[77])
        tampered["payload"] = {"run_id": "r", "index": 77,
                               "body": "the lie"}
        proof = inclusion_proof(self.records, 77)
        block = self.att["manifest"]["blocks"][proof["block"]]
        # the tampered RECORD's claimed hash is unchanged, but the
        # auditor recomputes the envelope hash from the content first
        import hashlib
        from protocol import canonicalize
        honest = hashlib.sha256(
            canonicalize(tampered)).hexdigest()
        self.assertFalse(verify_inclusion(
            honest, proof["position"], proof["siblings"],
            block["root"]))

    def test_attestation_signature_gates_trust(self):
        self.assertTrue(verify_attestation(self.att, "auditor-key"))
        self.assertFalse(verify_attestation(self.att, "wrong-key"))
        forged = dict(self.att)
        forged["signed_manifest"] = {
            **self.att["signed_manifest"], "record_count": 9_999_999}
        self.assertFalse(verify_attestation(forged, "auditor-key"))

    def test_staleness_is_declared(self):
        from query import journal_fingerprint
        manifest = self.att["manifest"]
        ledger = Ledger(self.path, clock=LogicalClock(BASE_MS))
        ledger.open()
        ledger.append("model.turn", {"run_id": "late", "index": 9999})
        ledger.close()
        with open(self.path) as f:
            records = [json.loads(line) for line in f if line.strip()]
        self.assertNotEqual(manifest["journal_fingerprint"],
                            journal_fingerprint(records))


class TestExternalVerifier(unittest.TestCase):
    """M36-3: the auditor's machine needs nothing but Python."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs, exist_ok=True)
        path = os.path.join(self.runs, "j.jsonl")
        ledger = Ledger(path, clock=LogicalClock(BASE_MS))
        ledger.open()
        for i in range(30):
            ledger.append("model.turn", {"run_id": "r", "index": i})
        ledger.close()
        self.att = attest(path, self.registry_stub(), signer_key="k3y")
        with open(path) as f:
            self.records = [json.loads(line) for line in f if line.strip()]

    def tearDown(self):
        self.tmp.cleanup()

    def registry_stub(self):
        from registry import Registry
        return Registry(self.runs)

    def _verify(self, manifest, record, proof, key=None):
        mpath = os.path.join(self.tmp.name, "m.json")
        rpath = os.path.join(self.tmp.name, "r.json")
        ppath = os.path.join(self.tmp.name, "p.json")
        json.dump(manifest, open(mpath, "w"))
        json.dump(record, open(rpath, "w"))
        json.dump(proof, open(ppath, "w"))
        cmd = [sys.executable,
               os.path.join(REPO, "tools", "verify_attestation.py"),
               "--manifest", mpath, "--record", rpath, "--proof", ppath]
        if key:
            cmd += ["--signer-key", key]
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=60)

    def test_external_verifier_accepts_the_honest_record(self):
        from merkle import inclusion_proof
        proof = inclusion_proof(self.records, 17)
        block = self.att["manifest"]["blocks"][proof["block"]]
        self.assertEqual(block["leaves"], 30)
        result = self._verify(self.att["signed_manifest"],
                              self.records[17], proof, key="k3y")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("VERIFIED", result.stdout)

    def test_external_verifier_rejects_the_lie(self):
        from merkle import inclusion_proof
        proof = inclusion_proof(self.records, 17)
        liar = dict(self.records[17])
        liar["payload"] = {"run_id": "r", "index": 17,
                           "body": "I was never here"}
        result = self._verify(self.att["manifest"], liar, proof,
                              key="k3y")
        self.assertEqual(result.returncode, 2)
        self.assertIn("REJECTED", result.stdout)

    def test_external_verifier_rejects_a_forged_manifest(self):
        from merkle import inclusion_proof
        proof = inclusion_proof(self.records, 17)
        forged = dict(self.att["manifest"])
        forged["blocks"] = [{**b, "root": "a" * 64}
                            for b in forged["blocks"]]
        forged_manifest = {**self.att["signed_manifest"],
                           "blocks": [{**b, "root": "a" * 64}
                                      for b in
                                      self.att["manifest"]["blocks"]]}
        result = self._verify(forged_manifest, self.records[17], proof,
                              key="k3y")
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
