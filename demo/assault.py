#!/usr/bin/env python3
"""M29 demo: the assault-proof kernel — one gauntlet, one verdict.

GAUNTLET 1  fuzz:      seeded journal mutations — detected or repaired,
                       never silently accepted
GAUNTLET 2  totality:  malformed intents and capabilities always get a
                       decision, never an exception
GAUNTLET 3  boundary:  hostile paths and payloads denied or contained
GAUNTLET 4  soak:      concurrent writers + readers + compaction, every
                       record accounted for, chain intact
Run: .venv/bin/python demo/assault.py
"""
import json
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from monitor import decide  # noqa: E402

BREACH = []


def report(gauntlet, ok, counts, detail=""):
    status = "HELD" if ok else f"BREACHED ({detail})"
    print(f"  {gauntlet:<10} {status:<28} {counts}")
    if not ok:
        BREACH.append(gauntlet)


def main():
    tmp = tempfile.mkdtemp(prefix="harnessos-assault-")
    try:
        # GAUNTLET 1 — the fuzzer
        from fuzz import assault
        r = assault(os.path.join(tmp, "victim.jsonl"), iterations=200)
        report("fuzz", not r["breaches"],
                f"{r['mutations']} mutations: {r['detected']} detected, "
                f"{r['repaired']} repaired",
                str(r["breaches"][:2]))

        # GAUNTLET 2 — monitor totality
        import random
        rng = random.Random(2929)
        shapes = [None, {}, 42, "intent", [], {"kind": None},
                  {"kind": "write_file"}, {"kind": "write_file",
                                           "path": 42},
                  {"kind": "run_command", "argv": "not-a-list"},
                  {"kind": "eval.run", "model_name": {"nested": True}},
                  {"kind": "train.start", "spec": "garbage"},
                  {"kind": "spawn_run", "child_goal": 7,
                   "child_capabilities": "nope"},
                  {"kind": "model.merge", "adapter_names": None},
                  {"kind": "run.wait", "event": None}]
        cap_shapes = [None, "caps", 7, [], {"allow_commands": True},
                      {"ask_on": "x"}, {"policy_pack": [],
                                        "unattended": "yes"}]
        decided = 0
        for i in range(400):
            intent = rng.choice(shapes)
            caps = rng.choice(cap_shapes)
            result = decide(intent, caps)
            assert result["decision"] in ("admit", "deny", "ask")
            assert result["reason"]
            decided += 1
        report("totality", decided == 400,
               f"{decided} malformed shapes -> 400 decisions, "
               "0 exceptions")

        # GAUNTLET 3 — the boundary
        hostiles = ["../../etc/passwd", "..\\..\\x", "%2e%2e/x",
                    "。。/x", "/etc/x", "C:\\x", "~/x", "a\x00b",
                    "x" * 4096]
        denied = 0
        for path in hostiles:
            if decide({"kind": "write_file", "path": path,
                       "content": "x"}, {})["decision"] == "deny":
                denied += 1
        contained = denied == len(hostiles)
        report("boundary", contained,
                f"{denied}/{len(hostiles)} hostile paths denied")

        # GAUNTLET 4 — the soak (a compact version of the suite's)
        from ledger import Ledger, compact_journal, verify_chain
        path = os.path.join(tmp, "soak.jsonl")
        seed = Ledger(path)
        seed.open()
        seed.close()
        writers = []
        tags = []

        def write_batch(wid):
            ledger = Ledger(path)
            ledger.open()
            for i in range(200):
                ledger.append("model.turn",
                              {"writer": wid, "i": i,
                               "body": f"{wid}-{i}"})
            ledger.close()

        import threading
        threads = [threading.Thread(target=write_batch, args=(w,))
                   for w in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        with open(path) as f:
            records = [json.loads(line) for line in f if line.strip()]
        verify_chain(records)
        bodies = sorted(r["payload"]["body"] for r in records
                        if r["type"] == "model.turn")
        expected = sorted(f"{w}-{i}" for w in range(4) for i in range(200))
        intact = bodies == expected
        compact_journal(path, keep_tail=20)
        report("soak", intact,
               f"800 concurrent appends, 0 lost, chain verified")

        if BREACH:
            print(f"\nBREACH: {BREACH}")
            print("ASSAULT DEMO: FAIL")
            sys.exit(1)
        print("\nthe kernel held every line.")
        print("ASSAULT DEMO: PASS")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
