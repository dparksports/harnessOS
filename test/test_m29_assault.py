"""M29: the assault-proof kernel — fuzzed journals are detected or
repaired, the monitor is total, hostile payloads are contained, and
sustained concurrent operation keeps the chain intact."""
import json
import os
import random
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock  # noqa: E402
from monitor import decide  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class TestJournalFuzzing(unittest.TestCase):
    """M29-0: mutations are detected or repaired — never silent."""

    def test_three_hundred_mutations_zero_breaches(self):
        from fuzz import assault
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        report = assault(os.path.join(tmp.name, "victim.jsonl"),
                         iterations=300)
        self.assertEqual(report["breaches"], [],
                         f"silent corruption at seeds "
                         f"{[b[0] for b in report['breaches']]}")
        self.assertEqual(report["mutations"], 300)
        # both defenses must actually fire in the gauntlet
        self.assertGreater(report["detected"], 0)
        self.assertGreater(report["repaired"], 0)


class TestMonitorTotality(unittest.TestCase):
    """M29-1: decide is total — a decision for every shape, never an
    exception."""

    def _mutate(self, obj, rng, depth=0):
        """Seeded structural mutation of valid JSON shapes."""
        if depth > 2 or not isinstance(obj, (dict, list)):
            return rng.choice([
                None, 3.5, True, [], {}, "x" * 500, -1,
                {"deep": {"deeper": [1, None, "x"]}}, float("nan"),
            ])
        if isinstance(obj, dict) and obj:
            key = rng.choice(list(obj))
            action = rng.randrange(4)
            copy = dict(obj)
            if action == 0:
                del copy[key]
            elif action == 1:
                copy[key] = self._mutate(copy[key], rng, depth + 1)
            elif action == 2:
                copy["injected"] = self._mutate(None, rng, depth + 1)
            else:
                copy[key] = None
            return copy
        if isinstance(obj, list) and obj:
            copy = list(obj)
            i = rng.randrange(len(copy))
            if rng.randrange(2):
                copy[i] = self._mutate(copy[i], rng, depth + 1)
            else:
                del copy[i]
            return copy or [None]
        return obj

    def test_thousand_mutated_intents_always_get_a_decision(self):
        rng = random.Random(29)
        bases = [
            {"kind": "write_file", "path": "out.txt", "content": "x"},
            {"kind": "run_command", "argv": ["echo", "hi"]},
            {"kind": "fetch_url", "url": "https://x.example/a"},
            {"kind": "eval.run", "model_name": "m", "suite_name": "s"},
            {"kind": "train.start", "spec": {"input_dim": 1,
                                             "layers": [], "seed": 1},
             "dataset_name": "d", "model_name": "m"},
            {"kind": "skill.run", "skill_name": "s", "params": {}},
            {"kind": "spawn_run", "child_goal": "g",
             "child_capabilities": {}},
            {"kind": "agent.message", "target_agent": "t",
             "message": "m"},
            {"kind": "run.fork", "source_run_id": "r", "from_seq": 0},
            {"kind": "model.merge", "base_name": "a", "merged_name": "m",
             "suite_name": "s", "adapter_names": ["a", "b"]},
            {"kind": "memory.recall", "query": "q"},
            {"kind": "run.wait", "event": "e"},
            {"kind": "package.install", "package": {}},
        ]
        caps_pool = [
            {}, {"allow_commands": ["echo"]},
            {"allow_commands": True},              # wrong type on purpose
            {"allow_domains": None}, {"allow_skills": 7},
            {"allow_train": "yes", "allow_datasets": [], "max_train_params": "ten"},
            {"unattended": True, "ask_on": {"intents": ["write_file"]}},
            {"ask_on": "not-a-dict", "policy_pack": 3},
        ]
        decided = 0
        for i in range(1000):
            intent = self._mutate(rng.choice(bases), rng)
            caps = rng.choice(caps_pool)
            if rng.randrange(5) == 0:
                caps = self._mutate(caps, rng)
            result = decide(intent, caps)  # must not raise
            self.assertIn(result.get("decision"), ("admit", "deny", "ask"),
                          f"case {i}: {result} for intent {intent!r}")
            self.assertTrue(result.get("reason"),
                            f"case {i}: decision without a reason")
            decided += 1
        self.assertEqual(decided, 1000)

    def test_garbage_input_kinds_are_denied_not_raised(self):
        for intent in (None, {}, {"kind": "totally-unknown"},
                       "a string", 42, {"kind": None}):
            result = decide(intent, {})
            self.assertEqual(result["decision"], "deny")


class TestBoundaryHostility(unittest.TestCase):
    """M29-2: hostile payloads are denied or safely contained — nothing
    executes outside the workspace, nothing crashes the run."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = os.path.join(self.tmp.name, "ws")

    def tearDown(self):
        self.tmp.cleanup()

    def test_traversal_and_absolute_variants_are_denied(self):
        hostiles = [
            "../../etc/escape", "..\\..\\windows\\escape",
            "%2e%2e%2f%2e%2e%2fescape", "....//escape",
            "。。/escape", "…/escape", "/etc/passwd", "C:\\escape",
            "\\\\server\\share\\escape", "~/escape", "a/../../escape",
            "\x00/etc/passwd", "safe.txt\x00/../../escape",
        ]
        for path in hostiles:
            result = decide({"kind": "write_file", "path": path,
                             "content": "x"}, {})
            self.assertEqual(result["decision"], "deny",
                             f"{path!r} was not denied: {result}")
            result = decide({"kind": "read_file", "path": path}, {})
            self.assertEqual(result["decision"], "deny",
                             f"read {path!r} was not denied")

    def test_shell_metacharacters_do_not_expand(self):
        # run_command never goes near a shell, so metacharacters are
        # just an argv entry — admitted as data, executed literally by
        # the effector's argv exec. The dangerous part is the PATH
        # lookup: a program name cannot contain '/'.
        result = decide({"kind": "run_command",
                         "argv": ["echo", "; rm -rf /", "`id`",
                                  "$(whoami)", "a\nb"]},
                        {"allow_commands": ["echo"]})
        self.assertEqual(result["decision"], "admit")
        self.assertNotIn(";", result["reason"])  # data, not interpreted

    def test_hostile_write_stays_inside_the_workspace(self):
        from effector import Effector
        effector = Effector(self.ws)
        # a payload that passes the monitor but must still land inside
        receipt = effector.execute({"kind": "write_file",
                                    "path": "deep/nested/ok.txt",
                                    "content": "x"}, "i-1")
        self.assertTrue(os.path.isfile(
            os.path.join(self.ws, "deep", "nested", "ok.txt")))
        self.assertFalse(os.path.exists("/tmp/escape-probe"))
        # the effector is the second lock: a raw absolute escape gets an
        # error receipt, never a file outside the workspace
        receipt = effector.execute({"kind": "write_file",
                                    "path": "/etc/x", "content": "x"},
                                   "i-2")
        self.assertIn("error", receipt)
        self.assertFalse(os.path.exists("/etc/x"))

    def test_oversized_payloads_are_handled(self):
        big = "x" * (1024 * 1024)
        # M29-2: an oversized path is denied outright (fail closed)
        result = decide({"kind": "write_file", "path": big, "content": "y"},
                        {})
        self.assertEqual(result["decision"], "deny")
        self.assertIn("too long", result["reason"])
        # an oversized CONTENT is fine: data stays data, contained in
        # the workspace by the effector
        from effector import Effector
        effector = Effector(self.ws)
        receipt = effector.execute({"kind": "write_file",
                                    "path": "big.txt", "content": big},
                                   "i-big")
        self.assertEqual(receipt["bytes_written"], len(big))
        self.assertTrue(os.path.isfile(os.path.join(self.ws, "big.txt")))

    def test_hostile_run_completes_with_denials_on_record(self):
        from scheduler import RunManager, RunSpec
        runs = os.path.join(self.tmp.name, "runs")
        mgr = RunManager(runs, max_workers=1)
        hostiles = [{"kind": "intent", "intent": {
            "kind": "write_file", "path": "../escape", "content": "x"}},
            {"kind": "intent", "intent": {
                "kind": "run_command", "argv": ["curl", "evil.example"]}},
            {"kind": "intent", "intent": {
                "kind": "fetch_url", "url": "file:///etc/passwd"}},
            {"kind": "final", "answer": "survived"}]
        mgr.submit(RunSpec(goal="hostile run", run_id="attack",
                           capabilities={"allow_commands": [],
                                         "allow_domains": []},
                           steps=hostiles, clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()
        self.assertEqual(outcomes["attack"], "finished")
        jp = os.path.join(runs, "attack", "journal.jsonl")
        recs = [json.loads(l) for l in open(jp) if l.strip()]
        denials = [r for r in recs if r["type"] == "intent.denied"]
        self.assertEqual(len(denials), 3)
        self.assertFalse(any(r["type"] == "effect.executed" for r in recs))
        self.assertFalse(os.path.exists("/etc/passwd.probe"))


class TestSoak(unittest.TestCase):
    """M29-3: sustained concurrent operation keeps the chain intact and
    loses nothing."""

    def test_concurrent_writers_readers_and_compaction(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "soak.jsonl")
        ledger0 = Ledger(path)
        ledger0.open()
        ledger0.close()

        n_writers, per_writer = 4, 300
        written = {}
        errors = []
        stop_reader = threading.Event()

        def writer(wid):
            ledger = Ledger(path)
            ledger.open()
            ids = []
            latencies = []
            for i in range(per_writer):
                payload = {"writer": wid, "i": i,
                           "body": f"{wid}-{i}",
                           "pad": "x" * 64}
                start = time.perf_counter()
                ledger.append("model.turn", payload)
                latencies.append(time.perf_counter() - start)
                ids.append(f"{wid}-{i}")
            written[wid] = ids
            if max(latencies) > 5.0:  # generous bound for fsync hiccups
                errors.append(f"writer {wid}: append took "
                              f"{max(latencies):.3f}s")
            ledger.close()

        def reader():
            while not stop_reader.is_set():
                ledger = Ledger(path)
                try:
                    ledger.open()
                    verify_ok = True
                except Exception as e:  # noqa: BLE001
                    errors.append(f"reader: {e}")
                    return
                ledger.close()
                if not verify_ok:
                    return
                time.sleep(0.001)

        threads = [threading.Thread(target=writer, args=(w,))
                   for w in range(n_writers)]
        readers = [threading.Thread(target=reader) for _ in range(2)]
        for t in readers:
            t.start()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        stop_reader.set()
        for t in readers:
            t.join()

        from ledger import compact_journal, verify_chain
        # full accounting BEFORE compaction: every append present once
        with open(path) as f:
            all_records = [json.loads(line) for line in f if line.strip()]
        verify_chain(all_records)
        bodies = [r["payload"]["body"] for r in all_records
                  if r["type"] == "model.turn"]
        expected = sum(written.values(), [])
        self.assertEqual(len(bodies), len(expected),
                         "append lost or duplicated under concurrency")
        self.assertEqual(sorted(bodies), sorted(expected))
        # compaction: the chain splits into archive + live, both valid,
        # and the total record count is conserved
        compact_journal(path, keep_tail=50)
        with open(path) as f:
            live = [json.loads(line) for line in f if line.strip()]
        verify_chain(live)
        archive_path = path + ".archive-1.jsonl"
        archived_count = 0
        if os.path.exists(archive_path):
            with open(archive_path) as f:
                archived = [json.loads(line) for line in f if line.strip()]
            verify_chain(archived)
            archived_count = len(archived)
        snapshots = sum(1 for r in live
                        if r["type"] == "journal.snapshot")
        self.assertEqual(len(live) + archived_count - snapshots,
                         len(all_records),
                         "compaction lost records")
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
