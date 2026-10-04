#!/usr/bin/env python3
"""M35 demo: the indexed ledger — the ledger stays queryable at scale.

BEAT 1  generate:  a large journal (500k records) is generated
BEAT 2  index:     the derived index is built and registered with its
                   fingerprint
BEAT 3  query:     a battery of queries — type, run, time slice, trace,
                   payload match — answered via the index
Run: .venv/bin/python demo/scale_query_demo.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from registry import Registry  # noqa: E402

N = 500_000
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def main():
    tmp = tempfile.TemporaryDirectory()
    path = os.path.join(tmp.name, "big.journal.jsonl")
    registry = Registry(os.path.join(tmp.name, "registry"))

    print(f"BEAT 1  generate:  {N:,} records...")
    start = time.perf_counter()
    with open(path, "w") as f:
        for i in range(N):
            rec = {
                "v": 1, "seq": i,
                "ts": datetime.fromtimestamp(
                    BASE_MS / 1000 + i // 10, tz=timezone.utc).isoformat(),
                "type": ("model.turn" if i % 5 else
                         ("run.started" if i % 3 else "sched.completed")),
                "payload": {"run_id": f"run-{i % 500}",
                            "trace_id": f"trace-{i % 1000}",
                            "index": i,
                            "note": "filler payload for scale"},
                "prev": "0" * 64, "hash": f"hash-{i}"}
            f.write(json.dumps(rec, sort_keys=True,
                               separators=(",", ":")) + "\n")
    gen_s = time.perf_counter() - start
    size_mb = os.path.getsize(path) / 1e6
    print(f"          done in {gen_s:.1f}s ({size_mb:.0f} MB)")

    print("BEAT 2  index:     derived accelerator built and registered")
    from query import index_for_journal, query_with_index
    with open(path) as f:
        records = [json.loads(line) for line in f if line.strip()]
    start = time.perf_counter()
    index = index_for_journal(path, registry)
    build_s = time.perf_counter() - start
    art = registry.by_name(
        f"journal-index:{os.path.basename(path)}")
    assert art is not None
    assert art["content"]["journal_fingerprint"] == \
        index["journal_fingerprint"]
    print(f"          built in {build_s:.2f}s, registered with "
          "fingerprint (staleness self-declared)")

    print("BEAT 3  query:     the battery")
    battery = [
        ("type", dict(type="sched.completed")),
        ("type+run", dict(type="model.turn", run_id="run-42")),
        ("trace", dict(trace="trace-777")),
        ("time slice", dict(since=records[100_000]["ts"],
                            until=records[150_000]["ts"])),
        ("payload", dict(payload_has={"index": 424_242})),
    ]
    for name, filters in battery:
        start = time.perf_counter()
        hits = query_with_index(records, index, count=True, **filters)
        ms = (time.perf_counter() - start) * 1000
        print(f"          {name:<10} -> {hits:,} match(es) in {ms:.1f} ms")
    # indexed results equal linear results (sampled)
    sample = query_with_index(records, index, type="model.turn",
                              run_id="run-42")
    linear_sample = [r for r in records
                     if r["type"] == "model.turn"
                     and r["payload"]["run_id"] == "run-42"]
    assert sample == linear_sample
    print("\n          indexed results identical to the linear scan")
    print("SCALE QUERY DEMO: PASS")
    tmp.cleanup()


if __name__ == "__main__":
    main()
