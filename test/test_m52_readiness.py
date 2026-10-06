"""M52: the readiness probe — liveness vs readiness split."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

from scheduler import RunManager  # noqa: E402
from server import serve_many  # noqa: E402

WORKFLOW = {"name": "greeter", "version": "1.0", "inputs": [],
            "steps": [{"name": "w", "kind": "intents", "intents": [
                {"kind": "write_file", "path": "x.txt", "content": "x"}]}],
            "capabilities_required": {}, "outputs": []}


class TestReadiness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        RunManager(self.runs).registry.register("workflow", "greeter",
                                                WORKFLOW, "prep")
        httpd = serve_many(self.runs, 0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        self.base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def tearDown(self):
        self.tmp.cleanup()

    def test_ready_when_healthy(self):
        with urllib.request.urlopen(self.base + "/v1/ready",
                                    timeout=30) as resp:
            payload = json.loads(resp.read())
        self.assertTrue(payload["ready"])
        self.assertEqual(payload["findings"], [])

    def test_unhealthy_serves_503_with_findings(self):
        sysj = os.path.join(self.runs, "system.journal.jsonl")
        with open(sysj, "a") as f:
            f.write('{"v": 1, "seq": 999, "bogus": true}\n')
        try:
            urllib.request.urlopen(self.base + "/v1/ready", timeout=30)
            raised = False
        except urllib.error.HTTPError as e:
            raised = True
            self.assertEqual(e.code, 503)
            payload = json.loads(e.read())
            self.assertFalse(payload["ready"])
            self.assertTrue(payload["findings"])
        self.assertTrue(raised)

    def test_health_stays_cheap_and_up(self):
        # liveness says up even when readiness would say no
        sysj = os.path.join(self.runs, "system.journal.jsonl")
        with open(sysj, "a") as f:
            f.write('{"v": 1, "seq": 999, "bogus": true}\n')
        with urllib.request.urlopen(self.base + "/health", timeout=30) as r:
            payload = json.loads(r.read())
        self.assertEqual(payload["status"], "ok")


if __name__ == "__main__":
    unittest.main()
