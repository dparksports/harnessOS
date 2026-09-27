import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from manifest import check_coverage, validate_manifest  # noqa: E402
from registry import Registry  # noqa: E402

VALID = {
    "name": "greeting", "version": "1.0", "inputs": ["who"],
    "steps": [
        {"name": "write", "kind": "intents", "intents": [
            {"kind": "write_file", "path": "{{who}}.txt",
             "content": "hello"}]},
        {"name": "confirm", "kind": "intents", "intents": [
            {"kind": "run_command", "argv": ["echo", "done"]}]},
    ],
    "capabilities_required": {"allow_commands": ["echo"]},
    "outputs": ["{{who}}.txt"],
}


class TestManifest(unittest.TestCase):
    def test_valid_manifest(self):
        validate_manifest(VALID)

    def test_rejections(self):
        bad = [
            None,
            {**VALID, "name": ""},
            {**VALID, "version": "1"},
            {**VALID, "steps": []},
            {**VALID, "steps": VALID["steps"] + [VALID["steps"][0]]},
            {**VALID, "steps": [{**VALID["steps"][0], "kind": "magic"}]},
            {**VALID, "steps": [{**VALID["steps"][0],
                                 "intents": [{"kind": "not-an-intent"}]}]},
            {**VALID, "steps": [{"name": "s", "kind": "skill"}]},
            {**VALID, "capabilities_required": {"allow_warp": True}},
            {**VALID, "outputs": "not-a-list"},
        ]
        for m in bad:
            with self.subTest(m=m):
                with self.assertRaises(ValueError):
                    validate_manifest(m)

    def test_coverage_via_real_monitor(self):
        check_coverage(VALID)  # echo declared → passes
        undeclared = {**VALID, "steps": [
            {"name": "fetch", "kind": "intents", "intents": [
                {"kind": "fetch_url", "url": "http://127.0.0.1:1/x"}]},
            {"name": "confirm", "kind": "intents", "intents": [
                {"kind": "run_command", "argv": ["echo", "done"]}]}]}
        with self.assertRaises(ValueError) as ctx:
            check_coverage(undeclared)
        self.assertIn("would be denied", str(ctx.exception))

    def test_registry_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg = Registry(tmp)
            reg.register("workflow", "greeting", VALID, "run-1")
            art = reg.by_name("greeting")
            self.assertEqual(art["content"], VALID)
            self.assertEqual(art["kind"], "workflow")


if __name__ == "__main__":
    unittest.main()
