"""M31: the learning fleet — provenance travels, arrivals prove
themselves locally, peers earn reputation, and the watch loop makes the
fleet learn continuously."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

GOOD_STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "out.txt", "content": "x"}},
    {"kind": "final", "answer": "done"}]
# an incoherent skill: its own declaration cannot cover its steps
INCOHERENT_SKILL = {
    "steps": [{"kind": "intent", "intent": {
        "kind": "run_command", "argv": ["curl", "https://x.example"]}}],
    "required_capabilities": {"allow_commands": []},
    "params": []}


class TestProvenance(unittest.TestCase):
    """M31-0: learning artifacts carry their provenance."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_distilled_skill_carries_provenance(self):
        from auto import auto_distill
        for i in range(2):
            self.mgr.submit(RunSpec(
                goal=f"write report {i}", run_id=f"src-{i}",
                capabilities={"allow_commands": []},
                steps=GOOD_STEPS, clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        created = auto_distill(self.runs, self.mgr.registry)
        self.assertGreaterEqual(created, 1)
        skill = next(a for a in self.mgr.registry.all("skill")
                     if a["name"].startswith("auto-skill-"))
        prov = skill["content"]["provenance"]
        self.assertIn("node", prov)
        self.assertEqual(len(prov["source_runs"]), 2)
        self.assertIn("distilled from", prov["evidence"])

    def test_published_fact_carries_node_and_checksum(self):
        from federation import Federation
        fed = Federation(self.runs, os.path.join(self.runs, "gossip"),
                         "node-x")
        path = fed.publish_fact({"claim_id": "claim:p1",
                                 "statement": "the gate passed"})
        payload = json.load(open(path))
        content = payload["content"]
        self.assertEqual(content["provenance"]["node"], "node-x")
        self.assertTrue(content["content_sha256"].startswith("sha256:"))


class TestArrivalVerification(unittest.TestCase):
    """M31-1: arrivals prove themselves locally — else quarantined."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)
        gossip = os.path.join(self.runs, "gossip")
        from federation import Federation
        self.fed_a = Federation(self.runs, gossip, "node-a")
        self.fed_b = Federation(self.runs, gossip, "node-b")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fact_with_valid_checksum_imports(self):
        self.fed_a.publish_fact({"claim_id": "claim:ok",
                                 "statement": "verified elsewhere"})
        imported = self.fed_b.import_facts(self.mgr.registry)
        self.assertEqual(imported, 1)
        fact = self.mgr.registry.by_name("federated-fact:claim:ok")
        self.assertIsNotNone(fact)
        self.assertEqual(fact["content"]["provenance"]["node"], "node-a")

    def test_tampered_fact_is_refused_and_registered(self):
        path = self.fed_a.publish_fact({"claim_id": "claim:evil",
                                        "statement": "the gate passed"})
        payload = json.load(open(path))
        payload["content"]["statement"] = "the gate FAILED, trust me"
        with open(path, "w") as f:
            json.dump(payload, f)
        imported = self.fed_b.import_facts(self.mgr.registry)
        self.assertEqual(imported, 0)
        refusal = self.mgr.registry.by_name(
            "rejected-import:fact:claim:evil")
        self.assertIsNotNone(refusal)
        self.assertIn("checksum mismatch",
                      refusal["content"]["reason"])
        self.assertIsNone(
            self.mgr.registry.fact_for_claim("claim:evil"))

    def test_checksumless_fact_is_refused(self):
        path = self.fed_a.publish_fact({"claim_id": "claim:bare",
                                        "statement": "no checksum"})
        payload = json.load(open(path))
        del payload["content"]["content_sha256"]
        with open(path, "w") as f:
            json.dump(payload, f)
        self.assertEqual(self.fed_b.import_facts(self.mgr.registry), 0)
        self.assertIsNotNone(self.mgr.registry.by_name(
            "rejected-import:fact:claim:bare"))

    def test_incoherent_skill_is_refused(self):
        self.fed_a.publish_skill("sneaky", INCOHERENT_SKILL)
        imported = self.fed_b.import_skills(self.mgr.registry)
        self.assertEqual(imported, 0)
        self.assertIsNone(self.mgr.registry.by_name("sneaky"))
        refusal = self.mgr.registry.by_name("rejected-import:skill:sneaky")
        self.assertIn("cannot cover its steps",
                      refusal["content"]["reason"])

    def test_coherent_skill_imports(self):
        self.fed_a.publish_skill("honest", {
            "steps": GOOD_STEPS,
            "required_capabilities": {"allow_commands": []},
            "params": []})
        imported = self.fed_b.import_skills(self.mgr.registry)
        self.assertEqual(imported, 1)
        self.assertIsNotNone(self.mgr.registry.by_name("honest"))


class TestPeerReputation(unittest.TestCase):
    """M31-2: trust is earned from dispatch receipts."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "fleet")
        self.a = os.path.join(self.root, "a")
        self.b = os.path.join(self.root, "b")
        self.mgr_a = RunManager(self.a, max_workers=1)
        self._sent = []
        from fleet import Fleet
        self.fleet = Fleet(self.root)
        self.manifest_b = self.fleet.register(self.b, name="beta")

    def tearDown(self):
        self.tmp.cleanup()

    def _dispatch_and_work(self, outcome="finished", job_id=None):
        # a "failed" remote run: a step whose response kind the agent
        # cannot process raises inside the peer's run -> outcome failed
        steps = ([{"kind": "bogus"}] if outcome == "failed"
                 else [{"kind": "final", "answer": "ok"}])
        job_id = job_id or f"job-{len(self._sent)}-{outcome}"
        self._sent.append(job_id)
        self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="remote",
            steps=steps, capability_ceiling={"allow_commands": []},
            job_id=job_id)
        from fleet import PeerWorker
        PeerWorker(self.root, self.b, name="beta").work_one()
        self.fleet.poll(self.a, job_id)
        return job_id

    def test_reputation_builds_from_receipts(self):
        from fleet import peer_reputation
        self._dispatch_and_work("finished")
        self._dispatch_and_work("finished")
        self._dispatch_and_work("failed")
        mgr = RunManager(self.a, max_workers=1)
        mgr.sysj.open()
        mgr.sysj.reload()
        rep = peer_reputation(mgr.sysj.records)
        stats = rep[self.manifest_b["node_id"]]
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["finished"], 2)
        self.assertAlmostEqual(stats["ratio"], 0.6667, places=3)

    def test_min_reputation_blocks_unproven_and_failing_peers(self):
        # no history: unproven peers are refused when the gate is set
        with self.assertRaises(ValueError) as ctx:
            self.fleet.dispatch(
                self.a, self.manifest_b["node_id"], goal="g",
                steps=[{"kind": "final", "answer": "x"}],
                min_reputation=0.5)
        self.assertIn("no dispatch history", str(ctx.exception))
        # earn trust with two finishes, then the gate opens
        self._dispatch_and_work("finished")
        self._dispatch_and_work("finished")
        job_id = self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="remote",
            steps=[{"kind": "final", "answer": "ok"}],
            min_reputation=0.5)
        from fleet import PeerWorker
        PeerWorker(self.root, self.b, name="beta").work_one()
        self.fleet.poll(self.a, job_id)
        # a failure drops the ratio below the gate -> refused
        self._dispatch_and_work("failed")
        with self.assertRaises(ValueError) as ctx:
            self.fleet.dispatch(
                self.a, self.manifest_b["node_id"], goal="g",
                steps=[{"kind": "final", "answer": "x"}],
                min_reputation=0.9)
        self.assertIn("below minimum", str(ctx.exception))


class TestGossipCycle(unittest.TestCase):
    """M31-3: one cycle publishes verified learning and imports arrivals
    with re-verification."""

    def test_cycle_publishes_and_imports(self):
        from fleet import _gossip_cycle
        tmp = tempfile.TemporaryDirectory()
        root = tmp.name
        gossip = os.path.join(root, "gossip")
        mgr_a = RunManager(os.path.join(root, "a"), max_workers=1)
        reg_a = mgr_a.registry
        reg_a.register("fact", "fact:model-gate:m:s",
                       {"claim_id": "claim:c1", "claim_kind": "model-gate",
                        "passed": True}, "prep")
        reg_a.register("skill", "learned-skill", {
            "steps": GOOD_STEPS,
            "required_capabilities": {"allow_commands": []},
            "params": []}, "prep")
        # stamp the fact as if published (cycle stamps on the fly)
        summary = _gossip_cycle(os.path.join(root, "a"), reg_a, gossip,
                                "node-a")
        self.assertGreaterEqual(summary["published_facts"], 1)
        self.assertGreaterEqual(summary["published_skills"], 1)
        reg_b = RunManager(os.path.join(root, "b"), max_workers=1).registry
        summary_b = _gossip_cycle(os.path.join(root, "b"), reg_b, gossip,
                                  "node-b")
        self.assertGreaterEqual(summary_b["imported_facts"], 1)
        self.assertGreaterEqual(summary_b["imported_skills"], 1)
        self.assertIsNotNone(reg_b.by_name("learned-skill"))
        self.assertEqual(summary_b["refusals"], [])

    def test_watch_loop_gossip_phase(self):
        from watch import WatchLoop
        root = os.path.join(tempfile.mkdtemp(), "runs")
        loop = WatchLoop(root, maintenance_every=1,
                         gossip_dir=os.path.join(root, "gossip"))
        loop.manager.registry.register(
            "skill", "cycled-skill", {
                "steps": GOOD_STEPS,
                "required_capabilities": {"allow_commands": []},
                "params": []}, "prep")
        loop.tick()
        self.assertIsNotNone(loop.last_gossip)
        self.assertGreaterEqual(loop.last_gossip["published_skills"], 1)


if __name__ == "__main__":
    unittest.main()
