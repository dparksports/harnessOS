import os
import sys
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from distiller import mine_skill  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def write_run(run_id, path, capabilities):
    return {"run_id": run_id, "capabilities": capabilities, "records": [
        {"v": 1, "seq": 0, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "run.started", "payload": {"run_id": run_id, "goal": "g",
         "capabilities": capabilities}},
        {"v": 1, "seq": 1, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "intent.proposed", "payload": {"run_id": run_id,
         "intent_id": "intent-1", "intent": {"kind": "write_file",
         "path": path, "content": "hello"}}},
        {"v": 1, "seq": 2, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "effect.executed", "payload": {"run_id": run_id,
         "intent_id": "intent-1", "receipt": {"kind": "write_file",
         "path": path, "bytes_written": 5}}},
        {"v": 1, "seq": 3, "ts": "t", "hash": "h" * 64, "prev": "0" * 64,
         "type": "run.finished", "payload": {"run_id": run_id,
         "answer": f"wrote {path}"}},
    ]}


class TestDistiller(unittest.TestCase):
    def test_two_same_shape_runs_distill_with_params(self):
        a = write_run("a", "greeting-a.txt", {"allow_commands": []})
        b = write_run("b", "greeting-b.txt", {"allow_commands": []})
        skill = mine_skill([a, b])
        self.assertIsNotNone(skill)
        # path and the final answer (which mentions it) both diverge
        self.assertEqual(skill["params"], ["p1", "p2"])
        self.assertEqual(skill["steps"][0]["intent"]["path"], "{{p1}}")
        self.assertEqual(skill["steps"][0]["intent"]["content"], "hello")
        self.assertIn("{{p2}}", skill["steps"][-1]["answer"])

    def test_different_shapes_distill_nothing(self):
        b = write_run("b", "greeting-b.txt", {})
        b["records"].insert(2, {"v": 1, "seq": 2, "ts": "t", "hash": "h" * 64,
                                "prev": "0" * 64, "type": "intent.proposed",
                                "payload": {"run_id": "b",
                                "intent_id": "intent-2",
                                "intent": {"kind": "list_dir", "path": ""}}})
        for rec in b["records"][3:]:
            rec["seq"] += 1
        self.assertIsNone(mine_skill([write_run("a", "a.txt", {}),
                                      b]))

    def test_failures_never_distill(self):
        a = write_run("a", "a.txt", {})
        a["records"].append({"v": 1, "seq": 4, "ts": "t", "hash": "h" * 64,
                             "prev": "0" * 64, "type": "intent.denied",
                             "payload": {"run_id": "a", "intent_id": "i",
                                         "reason": "nope"}})
        self.assertIsNone(mine_skill([a, write_run("b", "b.txt", {})]))

    def test_mining_is_deterministic(self):
        a = write_run("a", "a.txt", {})
        b = write_run("b", "b.txt", {})
        import json
        self.assertEqual(json.dumps(mine_skill([a, b]), sort_keys=True),
                         json.dumps(mine_skill([a, b]), sort_keys=True))

    def test_required_capabilities_are_the_safe_intersection(self):
        # both runs end with an echo step whose tag differs (-> param);
        # "echo" is exercised by the steps and common to both -> required;
        # "danger" is granted to one run only -> excluded
        def cmd_run(run_id, tag, caps):
            base = write_run(run_id, f"{run_id}.txt", caps)
            base["records"].insert(3, {"v": 1, "seq": 3, "ts": "t",
                                       "hash": "h" * 64, "prev": "0" * 64,
                                       "type": "intent.proposed",
                                       "payload": {"run_id": run_id,
                                       "intent_id": "intent-2",
                                       "intent": {"kind": "run_command",
                                       "argv": ["echo", tag]}}})
            for rec in base["records"][4:]:
                rec["seq"] += 1
            return base
        a = cmd_run("a", "tag-a", {"allow_commands": ["echo", "danger"]})
        b = cmd_run("b", "tag-b", {"allow_commands": ["echo"]})
        skill = mine_skill([a, b])
        self.assertEqual(skill["required_capabilities"]["allow_commands"],
                         ["echo"])
        self.assertEqual(skill["steps"][1]["intent"]["argv"],
                         ["echo", "{{p2}}"])


if __name__ == "__main__":
    unittest.main()
