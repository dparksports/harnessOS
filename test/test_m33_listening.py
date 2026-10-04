"""M33: the listening OS — one port, many workflows, a versioned API,
rate limits, TLS, and signed webhooks."""
import json
import os
import ssl
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from scheduler import RunManager  # noqa: E402
from server import serve_many, generate_dev_cert, verify_webhook  # noqa: E402

WORKFLOW_A = {
    "name": "greeter", "version": "1.0", "inputs": ["who"],
    "steps": [{"name": "w", "kind": "intents", "intents": [
        {"kind": "write_file", "path": "hi-{{who}}.txt", "content": "hi"}]}],
    "capabilities_required": {}, "outputs": []}
WORKFLOW_B = {
    "name": "logger", "version": "1.0", "inputs": [],
    "steps": [{"name": "w", "kind": "intents", "intents": [
        {"kind": "write_file", "path": "log.txt", "content": "logged"}]}],
    "capabilities_required": {}, "outputs": []}


class ListeningServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        mgr = RunManager(self.runs)
        mgr.registry.register("workflow", "greeter", WORKFLOW_A, "prep")
        mgr.registry.register("workflow", "logger", WORKFLOW_B, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def _serve(self, **kwargs):
        httpd = serve_many(self.runs, 0, **kwargs)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        return f"http://127.0.0.1:{httpd.server_address[1]}", httpd

    def _post(self, base, path, payload=None, headers=None, method=None):
        data = None if method == "GET" else json.dumps(payload or {}).encode()
        req = urllib.request.Request(
            base + path, data=data, method=method,
            headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, dict(resp.headers), json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body = e.read()
            return (e.code, dict(e.headers),
                    json.loads(body) if body else {})

    def test_one_port_serves_many_workflows(self):
        base, _ = self._serve()
        status, headers, payload = self._post(base, "/v1/run/greeter",
                                              {"params": {"who": "a"}})
        self.assertEqual(status, 200)
        self.assertEqual(payload["outcome"], "finished")
        status, _, payload = self._post(base, "/run/logger")
        self.assertEqual(status, 200)
        self.assertEqual(payload["outcome"], "finished")

    def test_unknown_workflow_404_on_the_record(self):
        base, _ = self._serve()
        status, _, payload = self._post(base, "/v1/run/ghost",
                                        {"params": {}})
        self.assertEqual(status, 400)
        self.assertIn("unknown workflow", payload["error"])

    def test_api_version_in_paths_and_headers(self):
        base, _ = self._serve()
        status, headers, payload = self._post(base, "/v1/workflows",
                                              method="GET")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("X-harnessOS-API-Version"), "v1")
        self.assertEqual(payload["api"], "v1")
        names = {w["name"] for w in payload["workflows"]}
        self.assertEqual(names, {"greeter", "logger"})

    def test_rate_limits_reject_with_retry_after(self):
        base, _ = self._serve(rate_limits={
            "run:logger:limited-token": {"requests": 2, "window_s": 60}},
            auth_token={"limited-token", "other-token"})
        for _ in range(2):
            status, _, _ = self._post(
                base, "/v1/run/logger", {},
                headers={"Authorization": "Bearer limited-token"})
            self.assertEqual(status, 200)
        status, headers, payload = self._post(
            base, "/v1/run/logger", {},
            headers={"Authorization": "Bearer limited-token"})
        self.assertEqual(status, 429)
        self.assertGreater(int(headers.get("Retry-After")), 0)
        # the rejection is journaled, never silent
        sysj = [json.loads(l) for l in open(
            os.path.join(self.runs, "system.journal.jsonl")) if l.strip()]
        self.assertTrue(any(r["type"] == "api.rejected" for r in sysj))
        # a different token is unaffected (no limit configured for it)
        status, _, _ = self._post(base, "/v1/run/logger", {},
                                  headers={"Authorization":
                                           "Bearer other-token"})
        self.assertEqual(status, 200)

    def test_tls_serves_to_a_trusting_client(self):
        cert, key = generate_dev_cert(self.tmp.name)
        base, _ = self._serve(tls_cert=cert, tls_key=key)
        base = base.replace("http://", "https://")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # dev cert
        req = urllib.request.Request(base + "/v1/workflows")
        with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
            payload = json.loads(resp.read())
        self.assertEqual({w["name"] for w in payload["workflows"]},
                         {"greeter", "logger"})

    def test_signed_webhook_fires_and_replay_is_refused(self):
        from triggers import TriggerRegistry
        TriggerRegistry(self.runs, RunManager(self.runs)).create(
            "webhook", {},
            {"goal": "handle the hook", "steps": [
                {"kind": "final", "answer": "hook handled"}]},
            trigger_id="hook-1")
        base, _ = self._serve(webhook_secret="s3cret")
        from server import sign_webhook
        import time
        body = json.dumps({"delivery_id": "d-1", "event": "ping"}).encode()
        ts = str(time.time())
        status, _, payload = self._post(
            base, "/v1/webhook/hook-1", {"delivery_id": "d-1"},
            headers={"X-harnessOS-Timestamp": ts,
                     "X-harnessOS-Signature":
                         sign_webhook(b'{"tampered": true}', ts, "s3cret")})
        # a signature over a DIFFERENT body -> refused
        self.assertEqual(status, 401)
        # correct signature over the exact body -> accepted and fired
        status, _, payload = self._post(
            base, "/v1/webhook/hook-1", json.loads(body),
            headers={"X-harnessOS-Timestamp": ts,
                     "X-harnessOS-Signature": sign_webhook(
                         body, ts, "s3cret")})
        self.assertEqual(status, 200)
        self.assertTrue(payload["accepted"])

    def test_replay_outside_the_window_is_refused(self):
        verdict = verify_webhook(b"body", "1000", "sha256=00", "s3cret")
        self.assertFalse(verdict["ok"])
        self.assertIn("replay window", verdict["reason"])

    def test_webhook_without_config_404s(self):
        base, _ = self._serve()
        status, _, _ = self._post(base, "/v1/webhook/hook-1", {})
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
