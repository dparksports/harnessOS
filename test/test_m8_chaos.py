import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from chaos import chaos_matrix, effects_signature  # noqa: E402
from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": f"f{i}.txt", "content": "x"}}
    for i in range(3)]
STEPS.append({"kind": "final", "answer": "all written"})

SPEC = {"goal": "write three files", "run_id": "chaos-writer",
        "capabilities": {"allow_commands": []}, "steps": STEPS}


class TestChaosMatrix(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs_root = os.path.join(self.tmp.name, "chaos")
        os.makedirs(self.runs_root, exist_ok=True)
        spec_path = os.path.join(self.tmp.name, "chaos-spec.json")
        with open(spec_path, "w") as f:
            json.dump(SPEC, f)
        self.worker_cmd = [sys.executable,
                           os.path.join(REPO, "demo", "run_worker.py"),
                           spec_path]

    def tearDown(self):
        self.tmp.cleanup()

    def _reference(self):
        ref_dir = os.path.join(self.runs_root, "reference")
        result = subprocess.run(self.worker_cmd + [ref_dir],
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr
        path = os.path.join(ref_dir, "chaos-writer", "journal.jsonl")
        with open(path, "rb") as f:
            raw = f.read()
        lines = [l for l in raw.split(b"\n") if l.strip()]
        records = [json.loads(l) for l in lines]
        return records, lines, path

    def test_matrix_zero_diverged(self):
        records, lines, _ = self._reference()
        self.assertGreater(len(records), 10)

        def resume_fn(k, seed_lines):
            pos = os.path.join(self.runs_root, f"pos-{k}")
            shutil.rmtree(pos, ignore_errors=True)
            os.makedirs(os.path.join(pos, "chaos-writer"), exist_ok=True)
            with open(os.path.join(pos, "chaos-writer", "journal.jsonl"),
                      "wb") as f:
                f.write(b"\n".join(seed_lines) + b"\n")
            result = subprocess.run(self.worker_cmd + [pos],
                                    capture_output=True, text=True,
                                    timeout=120)
            assert result.returncode == 0, result.stderr
            with open(os.path.join(pos, "chaos-writer",
                                   "journal.jsonl")) as f:
                recs = [json.loads(l) for l in f if l.strip()]
            return recs, None

        report = chaos_matrix(records, lines, resume_fn)
        self.assertEqual(report["diverged"], [])
        self.assertEqual(report["ref_answer"], "all written")

    def test_matrix_detects_broken_resume(self):
        records, lines, _ = self._reference()

        broken_spec = {**SPEC, "steps": STEPS[:-1] + [
            {"kind": "intent", "intent": {
                "kind": "write_file", "path": "extra.txt",
                "content": "injected"}},
            STEPS[-1]]}
        broken_spec_path = os.path.join(self.tmp.name, "broken-spec.json")
        with open(broken_spec_path, "w") as f:
            json.dump(broken_spec, f)
        broken_cmd = self.worker_cmd[:-1] + [broken_spec_path]

        def broken_resume_fn(k, seed_lines):
            # plant: a resume that injects an extra effect
            pos = os.path.join(self.runs_root, f"pos-broken-{k}")
            shutil.rmtree(pos, ignore_errors=True)
            os.makedirs(os.path.join(pos, "chaos-writer"), exist_ok=True)
            with open(os.path.join(pos, "chaos-writer", "journal.jsonl"),
                      "wb") as f:
                f.write(b"\n".join(seed_lines) + b"\n")
            result = subprocess.run(broken_cmd + [pos],
                                    capture_output=True, text=True,
                                    timeout=120)
            assert result.returncode == 0, result.stderr
            with open(os.path.join(pos, "chaos-writer",
                                   "journal.jsonl")) as f:
                recs = [json.loads(l) for l in f if l.strip()]
            return recs, None

        report = chaos_matrix(records, lines, broken_resume_fn)
        self.assertTrue(report["diverged"],
                        "the matrix failed to detect a broken resume")


if __name__ == "__main__":
    unittest.main()
