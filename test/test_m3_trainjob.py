import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from monitor import decide  # noqa: E402
from protocol import (  # noqa: E402
    RUN_FINISHED, TRAIN_CHECKPOINT, TRAIN_FINISHED,
)
from registry import Registry  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

SPEC = {"input_dim": 1, "layers": [{"kind": "linear", "units": 1}],
        "seed": 7}


def make_dataset(n=200):
    rows = [{"x": [0.001 + i / (n * 1.1)], "y": 0.0} for i in range(n)]
    for row in rows:
        row["y"] = 2 * row["x"][0] + 1
    return {"rows": rows}


class TestTrainStartAdmission(unittest.TestCase):
    def test_table(self):
        cases = [
            ("no allow_train denied",
             {"kind": "train.start", "spec": SPEC, "dataset_name": "ds",
              "model_name": "m"}, {}, "deny", "training not granted"),
            ("dataset not granted denied",
             {"kind": "train.start", "spec": SPEC, "dataset_name": "ds",
              "model_name": "m"},
             {"allow_train": True, "allow_datasets": ["other"]}, "deny",
             "not in allow_datasets"),
            ("over-budget spec denied",
             {"kind": "train.start", "spec": SPEC, "dataset_name": "ds",
              "model_name": "m"},
             {"allow_train": True, "allow_datasets": ["ds"],
              "max_train_params": 1}, "deny", "over budget"),
            ("valid training admitted",
             {"kind": "train.start", "spec": SPEC, "dataset_name": "ds",
              "model_name": "m"},
             {"allow_train": True, "allow_datasets": ["ds"],
              "max_train_params": 10}, "admit", None),
        ]
        for description, intent, caps, expected, reason in cases:
            with self.subTest(description):
                result = decide(intent, caps)
                self.assertEqual(result["decision"], expected)
                if reason:
                    self.assertIn(reason, result["reason"])


class TestTrainJob(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.registry = Registry(self.runs)
        self.registry.register("dataset", "ds-train", make_dataset(), "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def _submit_train(self, model_name, epochs=120):
        mgr = RunManager(self.runs, max_workers=1)
        run_id = mgr.submit_train(
            parent_run_id="supervisor", intent_id="intent-1", train_spec=SPEC,
            model_name=model_name, dataset_name="ds-train",
            dataset_rows=make_dataset()["rows"], epochs=epochs, lr=0.1,
            checkpoint_every=30)
        mgr.run_all()
        return mgr

    def test_training_converges_and_registers_model(self):
        self._submit_train("model-a")
        art = self.registry.by_name("model-a")
        self.assertIsNotNone(art)
        w = art["content"]["weights"]["w"]
        b = art["content"]["weights"]["b"]
        self.assertLess(abs(w * 0.5 + b - 2.0), 0.05)  # pred at x=0.5 vs y=2
        model_recs = [r for r in self.registry._all_records()
                      if r["payload"]["kind"] == "model"]
        self.assertEqual(len(model_recs), 1)

    def test_sched_records_train_outcome(self):
        mgr = self._submit_train("model-b")
        completed = [r for r in mgr.sysj.records
                     if r["type"] == "sched.completed"
                     and r["payload"]["run_id"].endswith(".train-intent-1")]
        self.assertEqual(completed[-1]["payload"]["outcome"], "finished")
        self.assertEqual(completed[-1]["payload"]["tokens_in"], 0)

    def test_kill_resume_produces_identical_model(self):
        runs_dir = os.path.join(self.tmp.name, "runs-kill")
        Registry(runs_dir).register("dataset", "ds-train", make_dataset(),
                                    "prep")
        intent = {"kind": "train.start", "spec": SPEC,
                  "dataset_name": "ds-train", "model_name": "model-killed",
                  "epochs": 120, "lr": 0.1, "checkpoint_every": 30}
        intent_path = os.path.join(self.tmp.name, "intent.json")
        dataset_path = os.path.join(self.tmp.name, "dataset.json")
        with open(intent_path, "w") as f:
            json.dump(intent, f)
        with open(dataset_path, "w") as f:
            json.dump(make_dataset(), f)
        cmd = [sys.executable, os.path.join(REPO, "demo", "train_worker.py"),
               "--runs-dir", runs_dir, "--intent-json", intent_path,
               "--dataset-json", dataset_path, "--slow-epoch-ms", "25"]

        train_journal = os.path.join(runs_dir, "supervisor.train-intent-1",
                                     "journal.jsonl")

        def kill_after_first_checkpoint():
            child = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            deadline = time.time() + 60
            while time.time() < deadline:
                if os.path.exists(train_journal):
                    with open(train_journal) as f:
                        text = f.read()
                    if '"train.checkpoint"' in text:
                        child.send_signal(signal.SIGKILL)
                        child.wait()
                        return True
                time.sleep(0.02)
            child.kill()
            return False

        self.assertTrue(kill_after_first_checkpoint(),
                        "no checkpoint before kill — timing drifted")

        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=120)
        resumed = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(resumed["outcome"], "finished")

        with open(train_journal) as f:
            recs = [json.loads(line) for line in f if line.strip()]
        resumed_marks = [r for r in recs if r["type"] == "run.resumed"]
        self.assertGreaterEqual(len(resumed_marks), 1)
        self.assertTrue(any(r["type"] == TRAIN_FINISHED for r in recs))
        verify_chain(recs)

        # uninterrupted reference, identical inputs
        ref_runs = os.path.join(self.tmp.name, "runs-ref")
        Registry(ref_runs).register("dataset", "ds-train", make_dataset(),
                                    "prep")
        ref_mgr = RunManager(ref_runs, max_workers=1)
        ref_mgr.submit_train(
            parent_run_id="supervisor", intent_id="intent-1", train_spec=SPEC,
            model_name="model-ref", dataset_name="ds-train",
            dataset_rows=make_dataset()["rows"], epochs=120, lr=0.1,
            checkpoint_every=30)
        ref_mgr.run_all()

        killed_reg = Registry(runs_dir)
        resumed_model = killed_reg.by_name("model-killed")
        ref_model = Registry(ref_runs).by_name("model-ref")
        self.assertEqual(resumed_model["content"]["weights"],
                         ref_model["content"]["weights"])


if __name__ == "__main__":
    unittest.main()
