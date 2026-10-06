"""M51: metrics v2 — durations, workflow counters, budget gauges."""
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from test_m24_operator import run_cli  # noqa: E402


class TestMetricsV2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "workflow greet", "--run-id", "wfrun")
        run_cli("--json", "--root", self.root,
                "budget", "set", "quarter", "--tokens", "9999")

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_families_present(self):
        from metrics import export_metrics
        text = export_metrics(os.path.join(self.root, "runs"))
        self.assertIn("harnessos_run_duration_seconds_bucket", text)
        self.assertIn("harnessos_run_duration_seconds_count", text)
        self.assertIn("harnessos_workflow_runs_total", text)
        self.assertIn('workflow="greet"', text)
        self.assertIn('harnessos_budget_tokens{budget="quarter"} 9999',
                      text)

    def test_histogram_counts_add_up(self):
        from metrics import export_metrics
        text = export_metrics(os.path.join(self.root, "runs"))
        inf_line = [l for l in text.splitlines()
                    if 'le="+Inf"' in l]
        self.assertEqual(len(inf_line), 1)
        count = int(inf_line[0].split()[-1])
        self.assertGreaterEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
