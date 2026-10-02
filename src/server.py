"""Serving endpoints: the full API surface over HTTP (M6-3 + M17-0).

Every request becomes a governed run with the same monitor, journal, and
capabilities. Grants come from operator config; request bodies cannot
elevate. Localhost-only in this milestone.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scheduler import RunManager

MAX_BODY = 64 * 1024


def serve(manifest_name, runs_dir, port, grants=None, auth_token=None):
    """Serve a registered workflow. Blocking; returns the server (for tests:
    run in a thread and call shutdown()).

    Grant postures: `grants=None` means the endpoint runs with the
    manifest's declared capabilities (operator trust — the localhost dev
    posture). `grants={}` delegates NOTHING: the run may only do steps
    that need no capabilities. `grants={...}` delegates exactly the named
    capabilities, and `run_workflow` intersects them with the manifest's
    declaration, so the run can never exceed the caller's grants."""
    manager = RunManager(runs_dir, max_workers=2)
    lock = threading.Lock()
    token = auth_token
    registered_grants = grants  # None vs {} are distinct postures

    class _Handler(BaseHTTPRequestHandler):
        def _json(self, payload, status=200):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                return self._json({"status": "ok",
                                   "manifest": manifest_name,
                                   "grants": sorted(
                                       (registered_grants or {}).keys())})
            if self.path == "/runs":
                runs = {}
                sysj = os.path.join(manager.runs_dir,
                                    "system.journal.jsonl")
                if os.path.exists(sysj):
                    with open(sysj) as f:
                        for line in f:
                            if not line.strip():
                                continue
                            rec = json.loads(line)
                            p = rec.get("payload", {})
                            if rec["type"] == "sched.completed":
                                runs[p["run_id"]] = p
                return self._json(runs)
            if self.path.startswith("/runs/"):
                run_id = self.path.split("/runs/")[1].split("/")[0]
                journal = os.path.join(manager.runs_dir, run_id,
                                       "journal.jsonl")
                if os.path.isfile(journal):
                    with open(journal) as f:
                        recs = [json.loads(l) for l in f if l.strip()]
                    return self._json(recs)
                return self._json({"error": "not found"}, 404)
            if self.path == "/metrics":
                from metrics import export_metrics
                return self._json({"metrics": export_metrics(
                    manager.runs_dir)})
            if self.path == "/workflows":
                workflows = manager.registry.all("workflow")
                return self._json({"workflows": [
                    {"name": w["name"], "version":
                     w["content"].get("version", "?")}
                    for w in workflows]})
            return self._json({"error": "not found"}, 404)

        def do_POST(self):
            if token and self.headers.get("Authorization", "") != \
                    f"Bearer {token}":
                return self._json({"error": "unauthorized"}, 401)
            if self.path == "/run":
                return self._do_run()
            return self._json({"error": "not found"}, 404)

        def _do_run(self):
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_BODY:
                return self._json({"error": "body too large"}, 413)
            raw = self.rfile.read(length)
            try:
                params = (json.loads(raw) if raw else {}).get("params", {})
            except json.JSONDecodeError:
                return self._json({"error": "invalid JSON"}, 400)
            try:
                with lock:
                    run_id = manager.run_workflow(
                        manifest_name, params, parent_run_id="endpoint",
                        caller_capabilities=(dict(registered_grants)
                                             if registered_grants
                                             is not None else None))
                    outcomes = manager.run_all()
                outcome = outcomes.get(run_id, "unknown")
                self._json({"run_id": run_id, "outcome": outcome})
            except ValueError as e:
                self._json({"error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001
                self._json({"error": f"run failed: {e}"}, 500)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    httpd.manifest_name = manifest_name
    httpd.runs_dir = runs_dir
    httpd.grants = registered_grants
    return httpd
