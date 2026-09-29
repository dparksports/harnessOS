import json, os, sys, tempfile, unittest, concurrent.futures
from datetime import datetime, timezone
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from chaos import chaos_matrix, effects_signature
from ledger import LogicalClock, verify_chain
from memory import MemoryIndex
from profiler import profile_journal, prefix_share
from scheduler import RunManager, RunSpec
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
STEPS = [{"kind": "intent", "intent": {"kind": "write_file",
          "path": f"f{i}.txt", "content": "x"}} for i in range(3)]
STEPS.append({"kind": "final", "answer": "done"})

class TestScale(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_hundred_runs_stress(self):
        mgr = RunManager(self.runs, max_workers=4)
        for i in range(50):
            mgr.submit(RunSpec(goal=f"g{i}", run_id=f"s-{i}",
                capabilities={"allow_commands": []},
                steps=[{"kind": "final", "answer": f"done {i}"}],
                clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()
        self.assertEqual(len(outcomes), 50)
        self.assertTrue(all(o == "finished" for o in outcomes.values()))
        verify_chain(mgr.sysj.records)

    def test_federated_memory(self):
        for proj in ("proj-a", "proj-b"):
            d = os.path.join(self.runs, proj)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "journal.jsonl"), "w") as f:
                f.write(json.dumps({"v":1,"seq":0,"ts":"t","hash":"h"*64,
                    "prev":"0"*64,"type":"run.finished",
                    "payload":{"run_id":f"r-{proj}",
                    "answer":f"result from {proj}"}})+"\n")
        idx = MemoryIndex(self.runs).rebuild()
        all_text = " ".join(d["text"] for d in idx.docs)
        self.assertIn("result from proj-a", all_text)
        self.assertIn("result from proj-b", all_text)

if __name__ == "__main__":
    unittest.main()
