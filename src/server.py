"""Serving endpoints: workflows over HTTP (M6-3).

The endpoint is a door, not a bypass — every request becomes a governed run
with the same monitor, journal, and capabilities. Grants come from operator
config; request bodies cannot elevate. Localhost-only in this milestone.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scheduler import RunManager

MAX_BODY = 64 * 1024


def serve(manifest_name, runs_dir, port, grants=None, auth_token=None):
    """Serve a registered workflow. Blocking; returns the server (for tests:
    run in a thread and call shutdown())."""
    manager = RunManager(runs_dir, max_workers=2)
    lock = threading.Lock()
    token = auth_token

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
                self._json({"status": "ok", "manifest": manifest_name,
                            "grants": sorted((grants or {}).keys())})
                return
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            if token and self.headers.get("Authorization", "") != \
                    f"Bearer {token}":
                return self._json({"error": "unauthorized"}, 401)
            if self.path != "/run":
                return self._json({"error": "not found"}, 404)
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_BODY:
                return self._json({"error": "body too large"}, 413)
            raw = self.rfile.read(length)
            try:
                params = (json.loads(raw) if raw else {}).get("params", {})
            except json.JSONDecodeError:
                return self._json({"error": "invalid JSON"}, 400)
            try:
                from manifest import validate_manifest
                with lock:  # POC serialization; the pool scales later
                    run_id = manager.run_workflow(
                        manifest_name, params, parent_run_id="endpoint")
                    outcomes = manager.run_all()
                manifest = manager.registry.by_name(manifest_name)["content"]
                validate_manifest(manifest)
                from scheduler import _subst
                workspace = os.path.join(manager.runs_dir, run_id,
                                         "workspace")
                outputs_present = {
                    _subst(o, params): os.path.exists(
                        os.path.join(workspace, _subst(o, params)))
                    for o in manifest.get("outputs", [])}
                outcome = outcomes.get(run_id, "unknown")
                self._json({"run_id": run_id, "outcome": outcome,
                            "outputs_present": outputs_present})
            except ValueError as e:
                self._json({"error": str(e)}, 400)
            except Exception as e:  # noqa: BLE001 — structured, never a trace
                self._json({"error": f"run failed: {e}"}, 500)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    server.manifest_name = manifest_name
    server.runs_dir = runs_dir
    server.grants = dict(grants or {})
    return server
