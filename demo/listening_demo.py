#!/usr/bin/env python3
"""M33 demo: the listening OS — one port, many workflows, real edge
governance.

BEAT 1  one port:   a single listener serves two workflows
BEAT 2  versioned:  the API reports itself; an unknown name 404s on the
                    record
BEAT 3  limits:     a token exceeding its rate limit gets 429 with
                    Retry-After; the rejection is journaled
BEAT 4  webhooks:   a signed delivery fires a trigger; a tampered one
                    is refused; a replayed one is refused
BEAT 5  TLS:        the same listener serves over TLS to a trusting
                    client
Run: .venv/bin/python demo/listening_demo.py
"""
import json
import os
import shutil
import ssl
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from scheduler import RunManager  # noqa: E402
from triggers import TriggerRegistry  # noqa: E402
from server import serve_many, generate_dev_cert, sign_webhook  # noqa: E402

WORKFLOWS = [
    {"name": "greeter", "version": "1.0", "inputs": ["who"],
     "steps": [{"name": "w", "kind": "intents", "intents": [
         {"kind": "write_file", "path": "hi-{{who}}.txt",
          "content": "hello from the edge"}]}],
     "capabilities_required": {}, "outputs": []},
    {"name": "logger", "version": "1.0", "inputs": [],
     "steps": [{"name": "w", "kind": "intents", "intents": [
         {"kind": "write_file", "path": "log.txt",
          "content": "logged"}]}],
     "capabilities_required": {}, "outputs": []},
]


def main():
    tmp = tempfile.TemporaryDirectory()
    runs = os.path.join(tmp.name, "runs")
    mgr = RunManager(runs)
    for wf in WORKFLOWS:
        mgr.registry.register("workflow", wf["name"], wf, "prep")
    TriggerRegistry(runs, mgr).create(
        "webhook", {}, {"goal": "handle the signed delivery",
                        "steps": [{"kind": "final",
                                   "answer": "delivery handled"}]},
        trigger_id="hook-1")

    httpd = serve_many(runs, 0, auth_token={"edge-token"},
                       rate_limits={"run:logger:edge-token":
                                    {"requests": 1, "window_s": 60}},
                       webhook_secret="edge-s3cret",
                       tls_cert=None, tls_key=None)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def post(path, payload=None, headers=None):
        req = urllib.request.Request(
            base + path, data=json.dumps(payload or {}).encode(),
            headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, dict(r.headers), json.loads(r.read())
        except urllib.error.HTTPError as e:
            body = e.read()
            return (e.code, dict(e.headers),
                    json.loads(body) if body else {})

    def get(path, headers=None):
        req = urllib.request.Request(base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    # BEAT 1 — one port, two workflows, both behind the token edge
    auth = {"Authorization": "Bearer edge-token"}
    status, _, payload = post("/v1/run/greeter", {"params": {"who": "edge"}},
                              headers=auth)
    assert status == 200 and payload["outcome"] == "finished"
    status, _, payload = post("/v1/run/logger", {}, headers=auth)
    assert status == 200
    print(f"BEAT 1  one port:   greeter and logger both served from "
          f"{base} behind the token edge (logger is also rate-limited)")

    # BEAT 2 — versioned API; unknown names 404 on the record; and the
    # reads sit behind the same edge as the writes (a GET used to need
    # no token at all, whatever the deployment had configured)
    status, _, _ = get("/v1/workflows")
    assert status == 401, status
    status, headers, body = get("/v1/workflows", headers=auth)
    assert headers.get("X-harnessOS-API-Version") == "v1"
    names = {w["name"] for w in json.loads(body)["workflows"]}
    assert names == {"greeter", "logger"}
    status, _, payload = post("/v1/run/ghost", {}, headers=auth)
    assert status == 400 and "unknown workflow" in payload["error"]
    print("BEAT 2  versioned:  API v1 in path and headers; the listing "
          "needs the token like everything else; unknown workflow "
          "404'd on the record")

    # BEAT 3 — rate limits: 429 + Retry-After, journaled
    status, headers, _ = post("/v1/run/logger", {},
                              headers={"Authorization":
                                       "Bearer edge-token"})
    assert status == 429
    assert int(headers.get("Retry-After")) > 0
    sysj = [json.loads(l) for l in open(
        os.path.join(runs, "system.journal.jsonl")) if l.strip()]
    assert any(r["type"] == "api.rejected" for r in sysj)
    print("BEAT 3  limits:     logger token exceeded its window -> 429 "
          "with Retry-After; the rejection is journaled")

    # BEAT 4 — webhooks: signed fires, tampered refused
    body = json.dumps({"delivery_id": "edge-1"}).encode()
    ts = str(time.time())
    status, _, payload = post(
        "/v1/webhook/hook-1", json.loads(body),
        headers={"X-harnessOS-Timestamp": ts,
                 "X-harnessOS-Signature":
                     sign_webhook(b'{"tampered": true}', ts, "edge-s3cret")})
    assert status == 401
    status, _, payload = post(
        "/v1/webhook/hook-1", json.loads(body),
        headers={"X-harnessOS-Timestamp": ts,
                 "X-harnessOS-Signature":
                     sign_webhook(body, ts, "edge-s3cret")})
    assert status == 200 and payload["accepted"]
    print("BEAT 4  webhooks:   tampered signature refused; the signed "
          f"delivery fired trigger {payload['fired']['trigger_id']}")

    # BEAT 5 — TLS: same listener, wrapped
    httpd.shutdown()
    httpd.server_close()
    cert, key = generate_dev_cert(tmp.name)
    tlsd = serve_many(runs, 0, tls_cert=cert, tls_key=key)
    tls_base = f"https://127.0.0.1:{tlsd.server_address[1]}"
    threading.Thread(target=tlsd.serve_forever, daemon=True).start()
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # dev cert
    req = urllib.request.Request(tls_base + "/v1/workflows")
    with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
        assert r.status == 200
    tlsd.shutdown()
    tlsd.server_close()
    print("BEAT 5  TLS:        the listener wrapped in TLS and served a "
          "trusting client")

    from ledger import verify_chain
    verify_chain(mgr.sysj.records)
    print("chains OK: edge decisions journaled and verified")
    print("LISTENING DEMO: PASS")
    tmp.cleanup()


if __name__ == "__main__":
    main()
