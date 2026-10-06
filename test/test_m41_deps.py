"""M41: the dependency graph — lineage as a queryable DAG."""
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


class TestDependencyGraph(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        self.mgr = RunManager(os.path.join(self.root, "runs"),
                              max_workers=1)
        self.registry = self.mgr.registry
        rows = {"rows": [{"x": [i / 100.0], "y": 2 * (i / 100.0) + 1}
                         for i in range(101)]}
        self.registry.register("dataset", "ds", rows, "prep")
        self.registry.register("eval_suite", "suite",
                               {"checks": [{"dataset_name": "ds",
                                            "max_error": 0.25}]}, "prep")
        self.mgr.submit(RunSpec(
            goal="train", run_id="trainer",
            capabilities={"allow_train": True, "allow_datasets": ["ds"],
                          "max_train_params": 10},
            steps=[{"kind": "intent", "intent": {
                "kind": "train.start",
                "spec": {"input_dim": 1,
                         "layers": [{"kind": "linear", "units": 1}],
                         "seed": 7},
                "dataset_name": "ds", "model_name": "model",
                "epochs": 100, "lr": 0.2, "suite_name": "suite"}},
                {"kind": "final", "answer": "trained"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        self.mgr.submit(RunSpec(
            goal="eval", run_id="evaluator", capabilities={"allow_eval": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": "model",
                "suite_name": "suite"}},
                {"kind": "final", "answer": "evaluated"}],
            clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()

    def tearDown(self):
        self.tmp.cleanup()

    def test_dag_from_lineage(self):
        from deps import build_graph, detect_cycles
        graph = build_graph(self.registry)
        self.assertFalse(detect_cycles(graph))
        model_parents = graph["model"]
        self.assertIn("ds", model_parents)  # trained from the dataset
        # the eval report lineage reaches the model and the suite
        report = self.registry.by_name("model.suite.report")
        report_parents = graph.get(report["name"], [])
        self.assertIn("model", report_parents)

    def test_dependency_closure(self):
        from deps import build_graph, dependencies
        graph = build_graph(self.registry)
        deps = dependencies(graph, "model")
        self.assertIn("ds", deps)  # the dataset it trained from

    def test_dependents_impact_analysis(self):
        from deps import build_graph, dependents
        graph = build_graph(self.registry)
        impacted = dependents(graph, "ds")
        self.assertIn("model", impacted)  # changing the dataset affects it

    def test_cycle_detection_on_synthetic_graphs(self):
        from deps import detect_cycles, topological_order
        clean = {"a": ["b"], "b": [], "c": ["a"]}
        self.assertEqual(detect_cycles(clean), [])
        order = topological_order(clean)
        self.assertLess(order.index("b"), order.index("a"))
        cyclic = {"a": ["b"], "b": ["a"]}
        self.assertTrue(detect_cycles(cyclic))
        with self.assertRaises(ValueError):
            topological_order(cyclic)

    def test_deps_cli(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "deps", "model")
        self.assertEqual(code, 0)
        self.assertIn("ds", payload["dependencies"])
        code, payload = run_cli("--json", "--root", self.root,
                                "deps", "ds", "--dependents")
        self.assertEqual(code, 0)
        self.assertIn("model", payload["dependents"])
        code, payload = run_cli("--json", "--root", self.root,
                                "deps", "ghost")
        self.assertEqual(code, 0)  # unknown names: an empty graph entry
        self.assertEqual(payload["dependencies"], [])


if __name__ == "__main__":
    unittest.main()
