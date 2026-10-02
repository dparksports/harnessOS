import json, os, sys, tempfile, threading, unittest, urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from server import serve
from scheduler import RunManager, RunSpec
from ledger import LogicalClock
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

MANIFEST = {"name": "greet-wf", "version": "1.0", "inputs": ["who"],
    "steps": [{"name": "write", "kind": "intents", "intents": [
        {"kind": "write_file", "path": "{{who}}.txt", "content": "hi"}]}],
    "capabilities_required": {}, "outputs": ["{{who}}.txt"]}

class TestConnected(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        RunManager(self.runs).registry.register("workflow", "greet-wf", MANIFEST, "prep")
        self.server = serve("greet-wf", self.runs, PORT)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_health(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health") as r:
            data = json.loads(r.read())
        self.assertEqual(data["status"], "ok")

    def test_runs_list(self):
        # run once
        urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{PORT}/run",
            data=json.dumps({"params": {"who": "a"}}).encode(),
            headers={"Content-Type": "application/json"}), timeout=30)
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/runs") as r:
            runs = json.loads(r.read())
        self.assertTrue(any("wf-" in k for k in runs))

    def test_workflows_list(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/workflows") as r:
            data = json.loads(r.read())
        self.assertTrue(any(w["name"] == "greet-wf" for w in data["workflows"]))

    def test_metrics_endpoint(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/metrics") as r:
            data = json.loads(r.read())
        self.assertIn("metrics", data)

PORT = 8917

if __name__ == "__main__":
    unittest.main()
