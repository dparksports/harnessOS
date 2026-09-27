import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from effector import Effector  # noqa: E402
from monitor import decide  # noqa: E402

FIXTURE_PORT = 8901
PAGE = b"<html><title>fixture page</title>" + b"x" * 3072 + b"</html>"


class _GetFixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


class TestMonitorV2Reads(unittest.TestCase):
    def test_table(self):
        cases = [
            ("relative read admitted",
             {"kind": "read_file", "path": "notes.txt"}, {"allow_read_paths": []},
             "admit"),
            ("read dotdot denied",
             {"kind": "read_file", "path": "../x"}, {}, "deny"),
            ("absolute read denied by default",
             {"kind": "read_file", "path": "/etc/hosts"}, {"allow_read_paths": []},
             "deny"),
            ("absolute read under allow_read_paths admitted",
             {"kind": "read_file", "path": "/var/data/input.csv"},
             {"allow_read_paths": ["/var/data"]}, "admit"),
            ("absolute read outside roots denied",
             {"kind": "read_file", "path": "/etc/hosts"},
             {"allow_read_paths": ["/var/data"]}, "deny"),
            ("list_dir default admitted", {"kind": "list_dir"}, {}, "admit"),
            ("empty read path denied", {"kind": "read_file", "path": ""}, {},
             "deny"),
        ]
        for description, intent, caps, expected in cases:
            with self.subTest(description):
                self.assertEqual(decide(intent, caps)["decision"], expected)


class TestMonitorV2Fetch(unittest.TestCase):
    def test_table(self):
        cases = [
            ("loopback denied by default",
             {"kind": "fetch_url", "url": "http://127.0.0.1/x"}, {}, "deny",
             "private"),
            ("link-local metadata denied",
             {"kind": "fetch_url", "url": "http://169.254.169.254/latest"},
             {}, "deny", "private"),
            ("localhost denied by default",
             {"kind": "fetch_url", "url": "http://localhost:8901/"}, {}, "deny",
             "private"),
            ("ftp scheme denied",
             {"kind": "fetch_url", "url": "ftp://example.com/x"},
             {"allow_domains": ["example.com"]}, "deny", "scheme"),
            ("public domain not allowlisted denied",
             {"kind": "fetch_url", "url": "https://example.com/x"}, {}, "deny",
             "not in allow_domains"),
            ("loopback explicitly allowed admitted",
             {"kind": "fetch_url", "url": "http://127.0.0.1:8901/page"},
             {"allow_domains": ["127.0.0.1:8901"]}, "admit", None),
            ("public domain allowlisted admitted",
             {"kind": "fetch_url", "url": "https://example.com/x"},
             {"allow_domains": ["example.com"]}, "admit", None),
            ("wrong port denied",
             {"kind": "fetch_url", "url": "http://127.0.0.1:9999/"},
             {"allow_domains": ["127.0.0.1:8901"]}, "deny", "private"),
        ]
        for description, intent, caps, expected, reason_part in cases:
            with self.subTest(description):
                result = decide(intent, caps)
                self.assertEqual(result["decision"], expected)
                if reason_part:
                    self.assertIn(reason_part, result["reason"])

    def test_capability_name(self):
        result = decide({"kind": "fetch_url", "url": "http://127.0.0.1:8901/page"},
                        {"allow_domains": ["127.0.0.1:8901"]})
        self.assertEqual(result["capability"], "domain:127.0.0.1:8901")


class TestEffectorFetch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fx = Effector(os.path.join(self.tmp.name, "ws"))
        self.server = ThreadingHTTPServer(("127.0.0.1", FIXTURE_PORT), _GetFixture)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_live_fetch_from_explicitly_allowed_localhost(self):
        decision = decide({"kind": "fetch_url", "url": f"http://127.0.0.1:{FIXTURE_PORT}/page"},
                          {"allow_domains": [f"127.0.0.1:{FIXTURE_PORT}"]})
        self.assertEqual(decision["decision"], "admit")
        receipt = self.fx.execute(
            {"kind": "fetch_url", "url": f"http://127.0.0.1:{FIXTURE_PORT}/page"},
            "intent-f1")
        self.assertEqual(receipt["status"], 200)
        self.assertGreater(receipt["bytes"], 2048)
        # ~3.1KB body crosses INLINE_LIMIT -> pass-by-reference handle (V2)
        self.assertTrue(receipt["truncated"])
        self.assertIn("fixture page", receipt["preview"])
        with open(os.path.join(self.fx.workspace, receipt["ref"])) as f:
            self.assertGreater(len(f.read()), 2048)

    def test_fetch_bad_url_is_error_receipt(self):
        receipt = self.fx.execute(
            {"kind": "fetch_url", "url": "http://127.0.0.1:9/nope"}, "intent-f2")
        self.assertIn("error", receipt)


if __name__ == "__main__":
    unittest.main()
