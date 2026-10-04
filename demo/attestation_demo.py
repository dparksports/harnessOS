#!/usr/bin/env python3
"""M36 demo: the attestation OS — the books proven to a stranger.

BEAT 1  attest:    the journal's Merkle root manifest, HMAC-signed, is
                   registered as an attestation artifact
BEAT 2  internal:  inclusion proofs verify inside the OS
BEAT 3  external:  the SAME proof verifies via tools/verify_attestation.py
                   — a stdlib-only script with zero OS imports
BEAT 4  tamper:    a lied-about record fails its proof; a forged
                   manifest fails the signature
Run: .venv/bin/python demo/attestation_demo.py
"""
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def main():
    tmp = tempfile.TemporaryDirectory()
    runs = os.path.join(tmp.name, "runs")
    os.makedirs(runs, exist_ok=True)
    path = os.path.join(runs, "quarterly-books.journal.jsonl")
    ledger = Ledger(path, clock=LogicalClock(BASE_MS))
    ledger.open()
    for i in range(1200):
        ledger.append("model.turn", {"run_id": f"audit-{i % 4}",
                                     "index": i,
                                     "entry": f"ledger entry {i}"})
    ledger.close()

    # BEAT 1 — attest
    from merkle import attest, inclusion_proof, verify_inclusion
    from registry import Registry
    registry = Registry(runs)
    att = attest(path, registry, signer_key="auditor-k3y")
    manifest = att["manifest"]
    print(f"BEAT 1  attest:    {manifest['record_count']} records in "
          f"{len(manifest['blocks'])} block(s); root manifest HMAC-signed "
          "and registered")

    # BEAT 2 — inclusion proofs inside the OS
    for seq in (0, 600, 1199):
        proof = inclusion_proof(self_records(path), seq)
        block = manifest["blocks"][proof["block"]]
        assert verify_inclusion(self_records(path)[seq]["hash"],
                                proof["position"], proof["siblings"],
                                block["root"])
    print("BEAT 2  internal:  inclusion proofs verified for records "
          "0, 600, 1199")

    # BEAT 3 — the external verifier (stdlib-only, no OS imports)
    work = os.path.join(tmp.name, "audit-package")
    os.makedirs(work, exist_ok=True)
    signed_manifest_path = os.path.join(work, "signed-manifest.json")
    with open(signed_manifest_path, "w") as f:
        json.dump(att["signed_manifest"], f, indent=1)
    record_path = os.path.join(work, "record-600.json")
    with open(record_path, "w") as f:
        json.dump(self_records(path)[600], f)
    proof_path = os.path.join(work, "proof-600.json")
    with open(proof_path, "w") as f:
        json.dump(inclusion_proof(self_records(path), 600), f)
    result = subprocess.run(
        [sys.executable, os.path.join(REPO, "tools",
                                      "verify_attestation.py"),
         "--manifest", signed_manifest_path, "--record", record_path,
         "--proof", proof_path, "--signer-key", "auditor-k3y"],
        capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    print(f"BEAT 3  external:  {result.stdout.strip()} "
          "(via tools/verify_attestation.py — no OS imports)")

    # BEAT 4 — tamper: the lie fails its proof; the forgery fails the sig
    liar = dict(self_records(path)[600])
    liar["payload"] = {"run_id": "audit-0", "index": 600,
                       "entry": "we never wrote this"}
    liar_path = os.path.join(work, "liar.json")
    with open(liar_path, "w") as f:
        json.dump(liar, f)
    result = subprocess.run(
        [sys.executable, os.path.join(REPO, "tools",
                                      "verify_attestation.py"),
         "--manifest", signed_manifest_path, "--record", liar_path,
         "--proof", proof_path, "--signer-key", "auditor-k3y"],
        capture_output=True, text=True, timeout=60)
    assert result.returncode == 2
    print(f"BEAT 4  tamper:    the lied-about record -> "
          f"{result.stdout.strip()}")
    forged = {**att["signed_manifest"], "record_count": 99_999}
    forged_path = os.path.join(work, "forged-manifest.json")
    with open(forged_path, "w") as f:
        json.dump(forged, f)
    result = subprocess.run(
        [sys.executable, os.path.join(REPO, "tools",
                                      "verify_attestation.py"),
         "--manifest", forged_path, "--record", record_path,
         "--proof", proof_path, "--signer-key", "auditor-k3y"],
        capture_output=True, text=True, timeout=60)
    assert result.returncode == 2
    print(f"          forged manifest -> {result.stdout.strip()}")

    from ledger import verify_chain
    verify_chain([json.loads(l) for l in open(path) if l.strip()])
    print("chains OK: the attested journal is the real journal")
    print("ATTESTATION DEMO: PASS")
    tmp.cleanup()


def self_records(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


if __name__ == "__main__":
    main()
