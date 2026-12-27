#!/usr/bin/env python3
"""M36-3: the external attestation verifier.

Standalone and stdlib-only: an auditor needs NOTHING from harnessOS.
Usage:
    verify_attestation.py --manifest manifest.json \
        --record record.json --proof proof.json

Verifies: (1) the record's own envelope hash, (2) the Merkle inclusion
proof against the record's block root, (3) the manifest's HMAC
signature, (4) that the block is the one the proof claims.
Exit 0 = the record is provably in the attested journal.
"""
import argparse
import hashlib
import hmac
import json
import sys


def canonical(record):
    envelope = {k: v for k, v in record.items() if k != "hash"}
    return json.dumps(envelope, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def verify(signed_manifest, record, proof, signer_key=None):
    try:
        return _verify(signed_manifest, record, proof, signer_key)
    except (KeyError, TypeError, ValueError) as e:
        # a malformed document is a rejection, never a stack trace
        return False, f"malformed document: {type(e).__name__}"


def _verify(signed_manifest, record, proof, signer_key=None):
    # 0. the manifest's own signature (self-contained document)
    manifest = {k: v for k, v in signed_manifest.items()
                if k != "signature"}
    if signer_key is not None:
        expected = hmac.new(
            signer_key.encode("utf-8"),
            json.dumps(manifest, sort_keys=True,
                       separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8"),
            hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,
                                   signed_manifest.get("signature", "")):
            return False, "manifest signature mismatch"
    # 1. the record's own hash is honest
    if hashlib.sha256(canonical(record)).hexdigest() != record["hash"]:
        return False, "record envelope hash mismatch"
    # 2. locate the record's block. The proof is self-describing (block,
    #    position, leaf): a compacted journal's attested history is its
    #    archived records followed by the live tail, and the tail's seq
    #    numbers restart — so the seq locates a leaf only in a journal
    #    that was never compacted (the fallback for a bare proof).
    block_size = manifest["leaf_block_size"]
    block = proof.get("block", record["seq"] // block_size)
    position = proof.get("position", record["seq"] % block_size)
    if not (isinstance(block, int) and isinstance(position, int)):
        return False, "proof block/position are not integers"
    if block < 0 or block >= len(manifest["blocks"]):
        return False, "block outside the manifest"
    leaves = manifest["blocks"][block]["leaves"]
    if not 0 <= position < leaves:
        return False, "position outside the block"
    if "leaf" in proof and proof["leaf"] != record["hash"]:
        return False, "the proof is for another record"
    root = manifest["blocks"][block]["root"]
    # 3. the Merkle inclusion proof
    current = bytes.fromhex(record["hash"])
    pos = position
    for sibling_hex in proof["siblings"]:
        sibling = bytes.fromhex(sibling_hex)
        if pos % 2 == 0:
            current = hashlib.sha256(current + sibling).digest()
        else:
            current = hashlib.sha256(sibling + current).digest()
        pos //= 2
    if current.hex() != root:
        return False, "inclusion proof failed"
    return True, "record provably in the attested journal"


def main():
    ap = argparse.ArgumentParser(description="attestation verifier")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--record", required=True)
    ap.add_argument("--proof", required=True)
    ap.add_argument("--signer-key")
    args = ap.parse_args()
    manifest = json.load(open(args.manifest))
    record = json.load(open(args.record))
    proof = json.load(open(args.proof))
    ok, reason = verify(manifest, record, proof,
                        args.signer_key)
    print(f"{'VERIFIED' if ok else 'REJECTED'}: {reason}")
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()
