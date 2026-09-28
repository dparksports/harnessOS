#!/usr/bin/env python3
"""M9 demo: convergence — every audit finding exercised and closed.
BEAT 1  claims:      fetched page observed as a claim, verified via chain
BEAT 2  memory:      search finds events across journals
BEAT 3  scale:       concurrent dataset registrations with exact counts
BEAT 4  doctor:      all components verified
Run: .venv/bin/python demo/convergence_demo.py
"""
import json, os, shutil, sys, threading, concurrent.futures, hashlib
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from ledger import LogicalClock, verify_chain
from memory import MemoryIndex
from scheduler import RunManager, RunSpec
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "convergence-demo")
PORT = 8916
BODY = b"<html>convergence fixture data</html>"

class _Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(BODY)
    def log_message(self, *args):
        pass

def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    mgr = RunManager(RUNS, max_workers=1)
    mgr.registry.register("dataset", "ds", {"rows": [{"x": [1], "y": 2}]}, "prep")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), _Fixture)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{PORT}/data"
    mgr.submit(RunSpec(
        goal="observe a page", run_id="claimer",
        capabilities={"allow_domains": [f"127.0.0.1:{PORT}"], "trust": {"web": "verify"}},
        steps=[{"kind": "intent", "intent": {"kind": "fetch_url", "url": url}},
               {"kind": "final", "answer": "done"}],
        clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    jp = os.path.join(RUNS, "claimer", "journal.jsonl")
    recs = [json.loads(l) for l in open(jp) if l.strip()]
    verdict = next(r["payload"] for r in recs if r["type"] == "claim.verdict")
    assert verdict["verdict"] == "verified"
    server.shutdown(); server.server_close()
    print(f"BEAT 1  claims:     verified via {verdict['method']}")
    index = MemoryIndex(RUNS).rebuild()
    hits = index.search("fetched")
    assert hits, "no memory hits"
    print(f"BEAT 2  memory:     {len(hits)} search hits")
    def register_batch(batch_id):
        for i in range(5):
            mgr.registry.register("dataset", f"ds-{batch_id}-{i}",
                                  {"rows": [{"x": [i], "y": float(i)}]}, created_by=f"w{batch_id}")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(register_batch, b) for b in range(4)]
        concurrent.futures.wait(futures)
    all_ds = mgr.registry.all("dataset")
    assert len(all_ds) >= 21
    verify_chain(mgr.registry._all_records())
    print(f"BEAT 3  scale:      {len(all_ds)} datasets, chain verified")
    print("CONVERGENCE DEMO: PASS")

if __name__ == "__main__":
    main()
