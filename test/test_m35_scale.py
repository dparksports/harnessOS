"""M35: the indexed ledger — composable queries, derived indexes with
declared staleness, and bounded-time queries at scale."""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock  # noqa: E402
from query import query, build_index, index_is_fresh, query_with_index
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def make_records(n=200):
    records = []
    for i in range(n):
        records.append({
            "v": 1, "seq": i,
            "ts": datetime.fromtimestamp(
                BASE_MS / 1000 + i, tz=timezone.utc).isoformat(),
            "type": "model.turn" if i % 3 else "run.started",
            "payload": {"run_id": f"run-{i % 7}",
                        "trace_id": f"trace-{i % 5}",
                        "index": i},
            "prev": "0" * 64, "hash": f"hash-{i}"})
    return records


class TestQueryEngine(unittest.TestCase):
    """M35-0: the pure filter combinator."""

    def setUp(self):
        self.records = make_records(200)

    def test_filter_by_type_and_run(self):
        hits = query(self.records, type="run.started")
        self.assertEqual(len(hits), len(
            [r for r in self.records if r["type"] == "run.started"]))
        hits = query(self.records, run_id="run-3")
        self.assertTrue(all(r["payload"]["run_id"] == "run-3"
                            for r in hits))
        self.assertEqual(len(hits), 29)  # i % 7 == 3, i < 200

    def test_time_range_inclusive(self):
        since = self.records[10]["ts"]
        until = self.records[19]["ts"]
        hits = query(self.records, since=since, until=until)
        self.assertEqual(len(hits), 10)

    def test_trace_and_payload_match(self):
        hits = query(self.records, trace="trace-2")
        self.assertTrue(all(r["payload"]["trace_id"] == "trace-2"
                            for r in hits))
        hits = query(self.records, payload_has={"index": 42})
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["payload"]["index"], 42)

    def test_count_mode_and_composition(self):
        count = query(self.records, type="model.turn",
                      run_id="run-1", count=True)
        records = query(self.records, type="model.turn", run_id="run-1")
        self.assertEqual(count, len(records))


class TestDerivedIndex(unittest.TestCase):
    """M35-1: the index knows what it was built from."""

    def test_index_accelerates_and_stays_exact(self):
        records = make_records(500)
        index = build_index(records)
        self.assertTrue(index_is_fresh(index, records))
        linear = query(records, type="model.turn", run_id="run-2")
        indexed = query_with_index(records, index, type="model.turn",
                                   run_id="run-2")
        self.assertEqual(linear, indexed)
        # staleness is declared, not silent
        stale = dict(index)
        self.assertFalse(index_is_fresh(
            {**stale, "journal_fingerprint": "sha256:old"},
            records))
        # a stale index falls back to the linear query
        stale_index = {**index, "journal_fingerprint": "sha256:old"}
        self.assertEqual(query_with_index(records, stale_index,
                                          type="model.turn",
                                          run_id="run-2"), linear)

    def test_index_registered_with_fingerprint(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "j.jsonl")
        ledger = Ledger(path, clock=LogicalClock(BASE_MS))
        ledger.open()
        for i in range(20):
            ledger.append("model.turn", {"run_id": f"r{i % 3}",
                                         "index": i})
        ledger.close()
        from registry import Registry
        registry = Registry(tmp.name)
        from query import index_for_journal
        index = index_for_journal(path, registry)
        art = registry.by_name(f"journal-index:{os.path.basename(path)}")
        self.assertIsNotNone(art)
        self.assertEqual(art["content"]["journal_fingerprint"],
                         index["journal_fingerprint"])
        # a fresh journal invalidates the stored index
        ledger = Ledger(path, clock=LogicalClock(BASE_MS))
        ledger.open()
        ledger.append("model.turn", {"run_id": "r-new", "index": 99})
        ledger.close()
        index2 = index_for_journal(path, registry)
        self.assertNotEqual(index["journal_fingerprint"],
                            index2["journal_fingerprint"])


class TestScale(unittest.TestCase):
    """M35-3: bounded-time queries over a large journal."""

    def test_large_journal_bounded_queries(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "big.jsonl")
        n = 50_000
        lines = []
        for i in range(n):
            rec = {"v": 1, "seq": i,
                   "ts": datetime.fromtimestamp(
                       BASE_MS / 1000 + i, tz=timezone.utc).isoformat(),
                   "type": "model.turn" if i % 2 else "run.started",
                   "payload": {"run_id": f"run-{i % 50}",
                               "trace_id": f"trace-{i % 100}",
                               "index": i},
                   "prev": "0" * 64, "hash": f"h-{i}"}
            lines.append(json.dumps(rec, sort_keys=True,
                                    separators=(",", ":")))
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n")
        with open(path) as f:
            records = [json.loads(line) for line in f if line.strip()]
        start = time.perf_counter()
        index = build_index(records)
        build_s = time.perf_counter() - start
        # indexed query must be far cheaper than the scan; assert bounded
        start = time.perf_counter()
        hits = query_with_index(records, index, type="model.turn",
                                run_id="run-3")
        indexed_s = time.perf_counter() - start
        start = time.perf_counter()
        expected = query(records, type="model.turn", run_id="run-3")
        linear_s = time.perf_counter() - start
        self.assertEqual(hits, expected)
        self.assertEqual(len(hits), 1000)
        self.assertLess(indexed_s, 0.5)
        self.assertLess(build_s, 5.0)
        print(f"\n  scale: {n} records — index {build_s * 1000:.0f} ms, "
              f"indexed query {indexed_s * 1000:.1f} ms vs linear "
              f"{linear_s * 1000:.0f} ms")


if __name__ == "__main__":
    unittest.main()
