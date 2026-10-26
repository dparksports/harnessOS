"""Verify the metal line's journal against the FROZEN Python contract.

Extracts JOURNAL lines from a metal serial log and runs them through
src/protocol.py + ledger.verify_chain — the same code that verifies
every Python-written journal. If this passes, the two kernels agree at
the byte level: one contract, two implementations (the Day 11 oracle's
daily warm-up).
"""
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import verify_chain  # noqa: E402


def extract(log_path):
    with open(log_path, "rb") as f:
        text = f.read().decode("utf-8", errors="replace")
    records = []
    for line in text.split("\n"):
        if not line.startswith("JOURNAL "):
            continue
        body = line[len("JOURNAL "):].rstrip("\r")
        try:
            records.append(json.loads(body))
        except json.JSONDecodeError:
            # a torn JOURNAL line is the real thing — the record being
            # printed when the power was cut. It is evidence, not an
            # error; the surviving prefix is what the resumed kernel
            # re-verified. Keep it out of the chain, note it.
            print(f"[verify] torn tail record (cut mid-print) — "
                  f"excluded from chain: {body[:60]}…")
    return records


def main():
    log = sys.argv[1]
    records = extract(log)
    if not records:
        print("no JOURNAL records found")
        return 2
    verify_chain(records)
    print(f"METAL VERIFY: {len(records)} records — chain OK under the Python contract")
    return 0


if __name__ == "__main__":
    sys.exit(main())
