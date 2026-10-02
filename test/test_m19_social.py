import json, os, sys, tempfile, unittest
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from ledger import LogicalClock, verify_chain
from scheduler import RunManager, RunSpec, RunSpec as RS, agent_reputation
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "out.txt", "content": "x"}},
    {"kind": "final", "answer": "done"}]

class TestSocial(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_negotiation_accepted(self):
        mgr = RunManager(self.runs, max_workers=1)
        self.mgr = mgr
        mgr.submit(RunSpec(goal="negotiate", run_id="proposer",
            capabilities={"allow_negotiate": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "agent.negotiate", "target_agent": "worker-1",
                "task_description": "write a file"}},
                {"kind": "final", "answer": "negotiated"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        recs = []
        jp = os.path.join(self.runs, "proposer", "journal.jsonl")
        with open(jp) as f:
            recs = [json.loads(l) for l in f if l.strip()]
        accepted = [r for r in recs if r["type"] == "negotiation.accepted"]
        self.assertEqual(len(accepted), 1)
        verify_chain(recs)

    def test_reputation_computed(self):
        mgr = RunManager(self.runs, max_workers=1)
        self.mgr = mgr
        for i in range(3):
            mgr.submit(RunSpec(goal=f"g{i}", run_id=f"worker-{i}",
                capabilities={"allow_commands": []},
                steps=[{"kind": "final", "answer": f"done {i}"}],
                clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        rep = agent_reputation(mgr.sysj.records)
        self.assertEqual(len(rep), 3)
        self.assertTrue(all(v["total_runs"] >= 1 for v in rep.values()))

    def test_agent_message_journaled(self):
        mgr = RunManager(self.runs, max_workers=1)
        self.mgr = mgr
        mgr.submit(RunSpec(goal="message", run_id="sender",
            capabilities={"allow_messages": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "agent.message", "target_agent": "receiver",
                "message": "hello from sender"}},
                {"kind": "final", "answer": "sent"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        jp = os.path.join(self.runs, "sender", "journal.jsonl")
        recs = [json.loads(l) for l in open(jp) if l.strip()]
        msgs = [r for r in recs if r["type"] == "agent.message"]
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0]["payload"]["message"], "hello from sender")

if __name__ == "__main__":
    unittest.main()
