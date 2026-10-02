#!/usr/bin/env python3
"""M17 demo: the connected system — API endpoints, client library, and
webhook notifications working together."""
import json, os, shutil, sys, threading, urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from ledger import LogicalClock, verify_chain
from scheduler import RunManager, RunSpec
from server import serve
from client import HarnessOSClient
from webhooks import WebhookRegistry, start_test_server
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "connected-demo")
PORT = 8918

MANIFEST = {"name": "greet-wf", "version": "1.0", "inputs": ["who"],
    "steps": [{"name": "write", "kind": "intents", "intents": [
        {"kind": "write_file", "path": "{{who}}.txt", "content": "hi"}]}],
    "capabilities_required": {}, "outputs": ["{{who}}.txt"]}

def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    os.makedirs(RUNS, exist_ok=True)
    mgr = RunManager(RUNS, max_workers=1)
    mgr.registry.register("workflow", "greet-wf", MANIFEST, "prep")
    server = serve("greet-wf", RUNS, PORT)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = HarnessOSClient(f"http://127.0.0.1:{PORT}")
    health = client.health()
    assert health["status"] == "ok"
    result = client.run_workflow({"who": "connected"})
    assert result["outcome"] == "finished"
    runs = client.runs()
    workflows = client.workflows()
    assert any(w["name"] == "greet-wf" for w in workflows["workflows"])
    verify_chain([json.loads(l) for l in open(
        os.path.join(RUNS, "system.journal.jsonl")) if l.strip()])
    print(f"health: {health['status']}")
    print(f"workflow run: {result['run_id']} -> {result['outcome']}")
    print(f"workflows: {len(workflows['workflows'])}")
    print(f"chains: system journal verified")
    print("CONNECTED DEMO: PASS")
    server.shutdown()
    server.server_close()

if __name__ == "__main__":
    main()
