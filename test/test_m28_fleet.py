"""M28: the fleet OS — node identity, the merged timeline, cross-node
dispatch, and fleet health."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "fleet.txt", "content": "from afar"}},
    {"kind": "final", "answer": "the peer did the work"}]


def run_cli(*argv):
    import io
    import contextlib
    from harness_cli import main
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(list(argv))
    out = buf.getvalue().strip()
    return code, (json.loads(out) if out else None)


class TestFleet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "fleet-root")
        self.a = os.path.join(self.root, "node-a")
        self.b = os.path.join(self.root, "node-b")
        from fleet import Fleet
        self.fleet = Fleet(self.root)
        self.mgr_a = RunManager(self.a, max_workers=1)
        self.mgr_b = RunManager(self.b, max_workers=1)
        self.manifest_a = self.fleet.register(self.a, name="alpha")
        self.manifest_b = self.fleet.register(self.b, name="beta")
        self.assertEqual(len(self.fleet.nodes()), 2)

    def tearDown(self):
        self.tmp.cleanup()

    def _work(self, mgr, run_id, goal, steps):
        mgr.submit(RunSpec(goal=goal, run_id=run_id,
                           capabilities={"allow_commands": []},
                           steps=steps, clock=LogicalClock(BASE_MS)))
        return mgr.run_all()

    def test_node_identity_is_durable(self):
        self._work(self.mgr_a, "a-run", "work",
                   [{"kind": "final", "answer": "done"}])
        manifest = self.fleet.register(self.a, name="alpha")
        self.assertEqual(manifest["node_id"], self.manifest_a["node_id"])
        self.assertGreaterEqual(manifest["head_seq"], 0)

    def test_merge_interleaves_and_verifies(self):
        self._work(self.mgr_a, "a-run", "node alpha work",
                   [{"kind": "final", "answer": "alpha done"}])
        self._work(self.mgr_b, "b-run", "node beta work",
                   [{"kind": "final", "answer": "beta done"}])
        merged = self.fleet.merge()
        self.assertEqual(sorted(merged["nodes"]),
                         sorted([self.manifest_a["node_id"],
                                 self.manifest_b["node_id"]]))
        self.assertEqual(merged["broken"], [])
        events = merged["events"]
        ts_list = [e["ts"] for e in events]
        self.assertEqual(ts_list, sorted(ts_list))  # one timeline
        nodes_seen = {e["node"] for e in events}
        self.assertEqual(len(nodes_seen), 2)
        types = [e["type"] for e in events]
        self.assertIn("run.finished", types)

    def test_merge_refuses_a_broken_node(self):
        self._work(self.mgr_a, "a-run", "work",
                   [{"kind": "final", "answer": "done"}])
        sysj = os.path.join(self.a, "system.journal.jsonl")
        with open(sysj, "a") as f:
            f.write('{"v": 1, "seq": 999, "bogus": true}\n')
        merged = self.fleet.merge()
        self.assertEqual(len(merged["broken"]), 1)
        self.assertIn(self.manifest_a["node_id"],
                      [b["node"] for b in merged["broken"]])

    def test_dispatch_runs_under_peer_monitor_and_receipt_comes_home(self):
        job_id = self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="remote write",
            steps=STEPS, capability_ceiling={"allow_commands": []},
            job_id="job-1")
        worker = self.fleet.PeerWorker if False else None  # noqa: F841
        from fleet import PeerWorker
        w = PeerWorker(self.root, self.b, name="beta")
        receipt = w.work_one()
        self.assertIsNotNone(receipt)
        self.assertEqual(receipt["outcome"], "finished")
        self.assertEqual(receipt["remote_run_id"], "dispatched-job-1")
        # the peer's own journal holds the governed run
        jp = os.path.join(self.b, "dispatched-job-1", "journal.jsonl")
        recs = [json.loads(l) for l in open(jp) if l.strip()]
        self.assertTrue(any(r["type"] == "effect.executed" for r in recs))
        # the receipt comes home, journaled once (read from disk — the
        # dispatch path uses its own manager instance)
        home = self.fleet.poll(self.a, job_id)
        self.assertEqual(home["outcome"], "finished")
        with open(os.path.join(self.a, "system.journal.jsonl")) as f:
            sysj = [json.loads(l) for l in f if l.strip()]
        sent = [r for r in sysj if r["type"] == "dispatch.sent"]
        received = [r for r in sysj if r["type"] == "dispatch.received"]
        self.assertEqual(len(sent), 1)
        self.assertEqual(len(received), 1)
        self.assertEqual(self.fleet.poll(self.a, job_id)["outcome"],
                         "finished")  # polling again does not re-journal

    def test_dispatch_to_unknown_peer_refused(self):
        with self.assertRaises(ValueError):
            self.fleet.dispatch(self.a, "ghost", goal="g", steps=STEPS)


class TestFleetCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "root")
        self.a = os.path.join(self.root, "a")
        self.b = os.path.join(self.root, "b")
        for d in (self.a, self.b):
            RunManager(d, max_workers=1).submit(RunSpec(
                goal="warm", run_id="warm-up",
                capabilities={"allow_commands": []},
                steps=[{"kind": "final", "answer": "warm"}],
                clock=LogicalClock(BASE_MS)))
            RunManager(d, max_workers=1).run_all()

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_status_merge(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "fleet", "add", self.a, "--name", "alpha")
        self.assertEqual(code, 0)
        run_cli("--json", "--root", self.root, "fleet", "add", self.b)
        code, payload = run_cli("--json", "--root", self.root,
                                "fleet", "status")
        self.assertEqual(code, 0)
        self.assertIs(payload["healthy"], True)
        self.assertEqual(len(payload["nodes"]), 2)
        self.assertTrue(all(n["chain"] == "verified"
                            for n in payload["nodes"]))
        code, payload = run_cli("--json", "--root", self.root,
                                "fleet", "merge")
        self.assertEqual(code, 0)
        self.assertEqual(len(payload["nodes"]), 2)
        self.assertGreater(payload["events"], 0)

    def test_broken_node_is_reported_not_hidden(self):
        run_cli("--json", "--root", self.root, "fleet", "add", self.a)
        run_cli("--json", "--root", self.root, "fleet", "add", self.b)
        sysj = os.path.join(self.b, "system.journal.jsonl")
        with open(sysj, "a") as f:
            f.write('{"v": 1, "seq": 999, "bogus": true}\n')
        code, payload = run_cli("--json", "--root", self.root,
                                "fleet", "status")
        self.assertEqual(code, 0)
        self.assertIs(payload["healthy"], False)
        beta = next(n for n in payload["nodes"]
                    if n["node"] != json.load(open(
                        os.path.join(self.a, "node.json")))["node_id"])
        self.assertIn("BROKEN", beta["chain"])
        code, payload = run_cli("--json", "--root", self.root,
                                "fleet", "merge")
        self.assertEqual(code, 1)  # a broken fleet cannot merge
        self.assertIn("broken", payload["error"])


if __name__ == "__main__":
    unittest.main()
