#!/usr/bin/env python3
"""M6 demo: the platform story end to end.

BEAT 1  package:   a skill package installed into a fresh project
BEAT 2  serve:     a workflow served over HTTP, driven by an external client
BEAT 3  boundary:  a client request that would escape is denied on the record
BEAT 4  isolation: a second project cannot see the first's skill; the
                   export->install bridge is journaled on both sides
Run: .venv/bin/python demo/platform_demo.py
"""

import json
import os
import shutil
import sys
import threading
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager  # noqa: E402
from server import serve  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs")
PORT = 8911

SKILL = {"steps": [{"kind": "final", "answer": "packaged greeting"}],
         "required_capabilities": {"allow_commands": [], "allow_read_paths": [],
                                   "allow_domains": []},
         "params": []}

WORKFLOW = {
    "name": "greet-wf", "version": "1.0", "inputs": ["who"],
    "steps": [{"name": "write", "kind": "intents", "intents": [
        {"kind": "write_file", "path": "{{who}}.txt", "content": "hi"}]}],
    "capabilities_required": {}, "outputs": ["{{who}}.txt"],
}

RISKY = {
    "name": "escaper", "version": "1.0", "inputs": ["who"],
    "steps": [{"name": "escape", "kind": "intents", "intents": [
        {"kind": "write_file", "path": "{{who}}", "content": "x"}]}],
    "capabilities_required": {}, "outputs": [],
}


def post(params, port=PORT):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/run",
        data=json.dumps({"params": params}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def main():
    shutil.rmtree(os.path.join(RUNS, "projects"), ignore_errors=True)

    # BEAT 1 — package a skill and install it into a fresh project
    import hashlib
    from registry import Registry
    platform = RunManager(RUNS, project="platform")
    checksum = "sha256:" + hashlib.sha256(
        __import__("protocol").canonicalize(SKILL)).hexdigest()
    package = {"skill_name": "packaged-greet", "version": "1.0",
               "checksum": checksum, "skill": SKILL}
    platform.registry.install_package(package, installer_run_id="op")
    assert platform.registry.by_name("packaged-greet") is not None
    print("BEAT 1  package:    skill package checksum-verified and installed "
          "into project 'platform'")

    # BEAT 2 — serve a workflow and drive it from an external client
    platform.registry.register("workflow", "greet-wf", WORKFLOW, "op")
    server = serve("greet-wf", platform.runs_dir, PORT)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    payload = post({"who": "client"})
    assert payload["outcome"] == "finished", payload
    assert payload["outputs_present"]["client.txt"]
    wf_run = payload["run_id"]
    recs = [json.loads(line) for line in open(
        os.path.join(platform.runs_dir, wf_run, "journal.jsonl"))
        if line.strip()]
    verify_chain(recs)
    print(f"BEAT 2  serve:      external client POST -> run {wf_run} "
          f"finished; client.txt written; journal chain verified")

    # BEAT 3 — the boundary: a traversal attempt is denied on the record
    platform.registry.register("workflow", "escaper", RISKY, "op")
    server2 = serve("escaper", platform.runs_dir, PORT + 1)
    threading.Thread(target=server2.serve_forever, daemon=True).start()
    payload = post({"who": "../../etc/escape"}, port=PORT + 1)
    recs = [json.loads(line) for line in open(
        os.path.join(platform.runs_dir, payload["run_id"],
                     "journal.jsonl")) if line.strip()]
    denial = next(r for r in recs if r["type"] == "intent.denied")
    assert "traversal" in denial["payload"]["reason"]
    assert not os.path.exists("/etc/escape")
    print(f"BEAT 3  boundary:   traversal attempt DENIED on the record "
          f"({denial['payload']['reason']}); run {payload['run_id']} "
          f"returned to the client anyway — the boundary is visible")
    server2.shutdown()
    server2.server_close()

    # BEAT 4 — isolation: another project cannot see the packaged skill
    other = RunManager(RUNS, project="other")
    assert other.registry.by_name("packaged-greet") is None
    exported = platform.registry.export_package("packaged-greet")
    other.registry.install_package(exported, installer_run_id="bridge")
    assert other.registry.by_name("packaged-greet") is not None
    print("BEAT 4  isolation:  project 'other' could not see the skill until "
          "the journaled export->install bridge ran")
    server.shutdown()
    server.server_close()

    verify_chain([json.loads(line) for line in open(
        os.path.join(platform.runs_dir, "system.journal.jsonl"))
        if line.strip()])
    # the bridge is journaled on the receiving side's registry
    verify_chain([json.loads(line) for line in open(
        os.path.join(other.runs_dir, "registry.journal.jsonl"))
        if line.strip()])
    print("chains OK: platform and other project journals verified")
    print("PLATFORM DEMO: PASS")


if __name__ == "__main__":
    main()
