# M6-3 — Serving endpoints

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m6/README.md`. Workflows run inside
the process; the platform exposes them: **an agent capability served over
HTTP**, with per-request capability grants and the full journal discipline.

## Scope
1. **`src/server.py`** — `serve(manifest_name, runs_dir, port, grants)`:
   - `ThreadingHTTPServer` on `127.0.0.1:<port>`; `POST /run` with JSON body
     `{"params": {...}}`;
   - each request creates a fresh `RunManager` view, executes
     `run_workflow(manifest_name, params, parent_run_id="endpoint")`, and
     returns `{"run_id", "outcome", "outputs_present": {...}}`;
   - per-request **grants** come from the server's configured `grants` dict
     (the operator decides what the endpoint may do — requests cannot elevate);
   - responses include the run id so clients can audit via `replay`.
2. **CLI**: `src/cli.py serve <manifest_name> [--port N]` — starts the
   endpoint (blocking; Ctrl-C stops). Fixed default port 8910.
3. Requests are size-capped (64 KB body) and errors return structured JSON
   (`{"error": ...}`), never a stack trace.

## Contract
The endpoint is a door, not a bypass: every request becomes a governed run —
same monitor, same journal, same capabilities. The grants dict is operator
config; request bodies cannot add capabilities.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests (fixture server pattern, fixed port 8911): (1) serve a two-write
manifest; POST valid params → 200, run_id returned, outputs exist, journal
chain verifies; (2) POST params requesting an ungranted path → the run
completes but the step denial is journaled (capability boundary holds);
(3) oversized body → structured error; (4) two concurrent POSTs → both runs
complete (order-insensitive assertions).

## Guardrails
Localhost-only in this milestone; no TLS, no auth tokens (both future work).
Update `PROGRESS.md`.
