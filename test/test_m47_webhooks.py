"""M47: reliable webhooks — retries with backoff, dead-letter on exhaust."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from webhooks import WebhookRegistry  # noqa: E402


class FlakyServer(BaseHTTPRequestHandler):
    fail_first = 2

    def do_POST(self):
        server = self.server
        if server.calls < FlakyServer.fail_first:
            server.calls += 1
            self.send_response(503)
            self.end_headers()
            return
        server.calls += 1
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class DeadServer(BaseHTTPRequestHandler):
    def do_POST(self):
        self.send_response(500)
        self.end_headers()

    def log_message(self, *args):
        pass


class TestReliableWebhooks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_transient_failures_retry_and_recover(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), FlakyServer)
        httpd.calls = 0
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        registry = WebhookRegistry(os.path.join(self.tmp.name, "w.json"))
        registry.register(f"http://127.0.0.1:{httpd.server_address[1]}")
        dead = registry.notify("run.finished", {"run_id": "r"},
                               max_retries=4, backoff_s=0.01)
        self.assertEqual(dead, [])
        self.assertGreaterEqual(httpd.calls, 3)

    def test_exhausted_delivery_dead_letters(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), DeadServer)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        path = os.path.join(self.tmp.name, "w.json")
        registry = WebhookRegistry(path)
        registry.register(f"http://127.0.0.1:{httpd.server_address[1]}")
        dead = registry.notify("run.finished", {"run_id": "r"},
                               max_retries=2, backoff_s=0.01)
        self.assertEqual(len(dead), 1)
        self.assertEqual(dead[0]["attempts"], 2)
        # persisted and queryable
        again = WebhookRegistry(path)
        self.assertEqual(len(again.dead_letters), 1)


if __name__ == "__main__":
    unittest.main()
