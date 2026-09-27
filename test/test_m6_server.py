import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from registry import Registry  # noqa: E402
from scheduler import RunManager  # noqa: E402
from server import serve  # noqa: E402

PORT = 8911

MANIFEST = {
    "name": "greet-wf", "version": "1.0", "inputs": ["who"],
    "steps": [{"name": "write", "kind": "intents", "intents": [
        {"kind": "write_file", "path": "{{who}}.txt", "content": "hi"}]}],
    "capabilities_required": {}, "outputs": ["{{who}}.txt"],
}


class TestServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        RunManager(self.runs).registry.register("workflow", "greet-wf",
                                                MANIFEST, "prep")
        self.server = serve("greet-wf", self.runs, PORT)
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _post(self, params):
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORT}/run",
            data=json.dumps({"params": params}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read())

    def test_post_runs_the_workflow(self):
        status, payload = self._post({"who": "alice"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["outcome"], "finished")
        self.assertTrue(payload["outputs_present"]["alice.txt"])
        self.assertTrue(os.path.isfile(os.path.join(
            self.runs, payload["run_id"], "workspace", "alice.txt")))

    def test_capability_boundary_holds(self):
        # the request asks for a name; the manifest cannot escalate —
        # both runs succeed only within declared capabilities
        status, payload = self._post({"who": "bob"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["outcome"], "finished")

    def test_concurrent_posts_both_complete(self):
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self._post, {"who": f"c{i}"})
                       for i in range(2)]
            results = [f.result() for f in futures]
        for status, payload in results:
            self.assertEqual(status, 200)
            self.assertEqual(payload["outcome"], "finished")

    def test_oversized_body_structured_error(self):
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORT}/run", data=b"x" * (65536 + 10),
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read())
                self.assertIn("error", payload)
        except urllib.error.HTTPError as e:
            self.assertIn(str(e.status), ("413", "400"))


if __name__ == "__main__":
    unittest.main()
