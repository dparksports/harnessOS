import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from bench import check_regression, save_baseline  # noqa: E402
from learning import cost_curve  # noqa: E402
from profiler import prefix_share  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class TestBench(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def test_regression_gate_fails_on_planted_regression(self):
        baseline = {"task-a": 100, "task-b": 200}
        latest = {"task-a": 100, "task-b": 260}  # +30%
        with self.assertRaises(AssertionError):
            check_regression(latest, baseline)

    def test_gate_passes_within_tolerance(self):
        baseline = {"task-a": 100}
        check_regression({"task-a": 105}, baseline)  # +5% within 10%

    def test_save_baseline_writes_file(self):
        path = os.path.join(self.tmp.name, "baseline.json")
        save_baseline({"task-a": {"optimized_tokens": 123}}, path)
        with open(path) as f:
            self.assertEqual(json.load(f), {"task-a": 123})

    def test_cli_bench_runs_end_to_end(self):
        # build two journals via the real pipeline (canned)
        from ledger import LogicalClock  # noqa: E402
        from model import CannedModel  # noqa: E402
        from scheduler import RunManager, RunSpec  # noqa: E402
        steps = [{"kind": "intent", "intent": {
            "kind": "write_file", "path": "bench.txt", "content": "x"}},
            {"kind": "final", "answer": "done"}]
        for run_id in ("bench-naive", "bench-opt"):
            mgr = RunManager(self.runs, max_workers=1)
            mgr.submit(RunSpec(goal="bench", run_id=run_id,
                               capabilities={"allow_commands": []},
                               model=CannedModel(steps),
                               clock=LogicalClock(BASE_MS)))
            mgr.run_all()
        result = subprocess.run(
            [sys.executable, os.path.join(REPO, "src", "cli.py"),
             "cost-curve",
             os.path.join(self.runs, "bench-naive", "journal.jsonl"),
             os.path.join(self.runs, "bench-opt", "journal.jsonl")],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0)
        self.assertIn("decay_ratio", result.stdout)

    def test_prefix_share_on_stable_fixture(self):
        from profiler import prefix_share
        recs = [
            {"type": "model.turn", "payload": {"context":
             "[GOAL]\ng\n[CAPABILITIES]\n{}\n[RESULTS]\n\n[HISTORY]\na"}},
            {"type": "model.turn", "payload": {"context":
             "[GOAL]\ng\n[CAPABILITIES]\n{}\n[RESULTS]\n\n[HISTORY]\na\nb"}},
        ]
        report = prefix_share(recs)
        self.assertGreater(report["mean"], 0.6)


if __name__ == "__main__":
    unittest.main()
