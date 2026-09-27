#!/usr/bin/env python3
"""v0.2 demo: research-lite — read a note, fetch an allowed page, summarize.

Proves: the new syscalls, the domain capability, and pass-by-reference (the
~3KB page crosses INLINE_LIMIT and lands in the artifact store as a handle).
Run: .venv/bin/python demo/research_lite.py
"""

import os
import shutil
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from agent import Agent  # noqa: E402
from ledger import LogicalClock, verify_chain  # noqa: E402
from model import CannedModel  # noqa: E402

PORT = 8901
RUN_ID = "research-lite"
PAGE = (b"<html><head><title>Fixture Research Page</title></head><body>"
        + b"<p>lorem ipsum dolor sit amet </p>" * 90
        + b"</body></html>")  # ~3KB: crosses INLINE_LIMIT on purpose
NOTES = "research notes: the fixture page title is the deliverable\n"
BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class _PageHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


def main():
    run_dir = os.path.join(REPO, "runs", RUN_ID)
    workspace = os.path.join(run_dir, "workspace")
    shutil.rmtree(run_dir, ignore_errors=True)
    os.makedirs(workspace, exist_ok=True)
    with open(os.path.join(workspace, "notes.txt"), "w") as f:
        f.write(NOTES)

    server = ThreadingHTTPServer(("127.0.0.1", PORT), _PageHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        steps = [
            {"kind": "intent", "intent": {
                "kind": "read_file", "path": "notes.txt"}},
            {"kind": "intent", "intent": {
                "kind": "fetch_url",
                "url": f"http://127.0.0.1:{PORT}/page"}},
            {"kind": "intent", "intent": {
                "kind": "write_file", "path": "summary.md",
                "content": ("# Summary\n\nSource: Fixture Research Page "
                            "(fetched under the allow_domains grant)\n")}},
            {"kind": "final",
             "answer": ("Read the note, fetched the page (handle-based), "
                        "wrote summary.md.")},
        ]
        agent = Agent(
            journal_path=os.path.join(run_dir, "journal.jsonl"),
            run_id=RUN_ID,
            goal="Research the fixture page and summarize it.",
            capabilities={"allow_domains": [f"127.0.0.1:{PORT}"]},
            model=CannedModel(steps),
            workspace=workspace,
            clock=LogicalClock(BASE_MS))
        finished = agent.run()
    finally:
        server.shutdown()
        server.server_close()

    records = agent.journal.records
    fetch_effect = next(r for r in records
                        if r["type"] == "effect.executed"
                        and r["payload"]["receipt"]["kind"] == "fetch_url")
    receipt = fetch_effect["payload"]["receipt"]
    assert receipt.get("truncated") and receipt.get("ref"), \
        f"expected a handle for the 3KB page, got {receipt.keys()}"
    assert os.path.isfile(os.path.join(workspace, "summary.md"))
    assert any(r["type"] == "run.finished" for r in records)
    verify_chain(records)

    print(f"BEAT 1  read:     notes.txt read under the workspace-root grant")
    print(f"BEAT 2  fetch:    page fetched via domain grant "
          f"127.0.0.1:{PORT} -> handle {receipt['ref']} "
          f"({receipt['bytes']} bytes, truncated: 256-char preview in context)")
    print(f"BEAT 3  write:    summary.md written; run.finished: "
          f"{finished['payload']['answer']}")
    print(f"chain OK: {len(records)} records; the 3KB page lives in the "
          f"artifact store, not in the context")
    print("RESEARCH-LITE DEMO: PASS")


if __name__ == "__main__":
    main()
