"""M38: the budget economy — spend derived from journals, budgets
enforced at admission, forecasts labeled as estimates."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from test_m24_operator import run_cli  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class TestSpendDerivation(unittest.TestCase):
    """M38-0: spend is derived from journals only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        # a provider-shaped run: usage with cost (via a local fixture is
        # out of scope here — the usage block itself is the unit)
        self.runs = os.path.join(self.root, "runs")
        from ledger import Ledger
        ledger = Ledger(os.path.join(self.runs, "paid", "journal.jsonl"),
                        clock=LogicalClock(BASE_MS))
        os.makedirs(os.path.join(self.runs, "paid"), exist_ok=True)
        ledger = Ledger(os.path.join(self.runs, "paid", "journal.jsonl"),
                        clock=LogicalClock(BASE_MS))
        ledger.open()
        ledger.append("run.started", {"run_id": "paid", "goal": "g",
                                      "capabilities": {}})
        ledger.append("model.turn", {"run_id": "paid", "index": 0,
                                     "usage": {"input_tokens": 1000,
                                               "output_tokens": 200,
                                               "cost_usd": 0.5}})
        ledger.append("run.finished", {"run_id": "paid",
                                       "answer": "done"})
        ledger.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_project_spend_aggregates(self):
        from spend import project_spend
        spend = project_spend(self.runs)
        self.assertEqual(spend["total"]["tokens"]["in"], 1000)
        self.assertAlmostEqual(spend["total"]["cost_usd"], 0.5)
        self.assertGreaterEqual(len(spend["runs"]), 1)


class TestBudgetEnforcement(unittest.TestCase):
    """M38-1: over-budget runs are denied at admission, on the record."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        self.runs = os.path.join(self.root, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def test_over_budget_run_denied_at_admission(self):
        from spend import project_spend, check_budget
        mgr = RunManager(self.runs, max_workers=1)
        # burn spend first
        mgr.submit(RunSpec(goal="burn", run_id="burner",
                           capabilities={"allow_commands": []},
                           steps=[{"kind": "final",
                                   "answer": "x" * 400}],
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        spend = project_spend(self.runs)
        used = spend["total"]["tokens"]["in"]
        mgr.registry.register("budget", "tiny",
                              {"tokens": used}, "operator")
        # a run naming the budget is refused at ADMISSION — the submit
        # itself raises, and the refusal is journaled with the numbers
        with self.assertRaises(ValueError) as ctx:
            mgr.submit(RunSpec(goal="one more", run_id="over",
                               capabilities={"allow_commands": [],
                                             "budget": "tiny"},
                               steps=[{"kind": "final", "answer": "no"}],
                               clock=LogicalClock(BASE_MS)))
        self.assertIn("tiny", str(ctx.exception))
        quota = [r for r in mgr.sysj.records
                 if r["type"] == "quota.exceeded"]
        self.assertEqual(len(quota), 1)
        self.assertIn("tiny", quota[0]["payload"]["reason"])
        self.assertFalse(os.path.isfile(os.path.join(
            self.runs, "over", "journal.jsonl")))

    def test_under_budget_runs_admitted(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.registry.register("budget", "roomy", {"tokens": 10_000_000},
                              "operator")
        mgr.submit(RunSpec(goal="fine", run_id="ok-run",
                           capabilities={"allow_commands": [],
                                         "budget": "roomy"},
                           steps=[{"kind": "final", "answer": "yes"}],
                           clock=LogicalClock(BASE_MS)))
        outcomes = mgr.run_all()
        self.assertEqual(outcomes["ok-run"], "finished")


class TestForecast(unittest.TestCase):
    """M38-2: trend projection, labeled as an estimate."""

    def test_rising_trend_projected(self):
        from spend import forecast
        rising = [{"tokens": {"in": 100 * (i + 1), "out": 0}}
                  for i in range(6)]
        result = forecast(rising, horizon=5)
        self.assertEqual(result["trend"], "rising")
        self.assertGreater(result["estimate"], 0)
        self.assertIn("estimate", result["note"])

    def test_insufficient_history_is_honest(self):
        from spend import forecast
        result = forecast([{"tokens": {"in": 10, "out": 0}}], horizon=5)
        self.assertIsNone(result["estimate"])


class TestMoneyCLI(unittest.TestCase):
    """M38-3: the operator's money surface."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "paid work", "--run-id", "p1", "--stub")

    def tearDown(self):
        self.tmp.cleanup()

    def test_spend_budget_forecast_commands(self):
        code, payload = run_cli("--json", "--root", self.root, "spend")
        self.assertEqual(code, 0)
        self.assertGreater(payload["total"]["tokens"]["in"], 0)
        code, payload = run_cli("--json", "--root", self.root,
                                "budget", "set", "quarter",
                                "--tokens", "1000000", "--cost", "5.0")
        self.assertEqual(code, 0)
        code, payload = run_cli("--json", "--root", self.root,
                                "budget", "ls")
        self.assertIn("quarter", [b["name"] for b in payload["budgets"]])
        code, payload = run_cli("--json", "--root", self.root,
                                "forecast")
        self.assertEqual(code, 0)
        self.assertIn("note", payload)


if __name__ == "__main__":
    unittest.main()
