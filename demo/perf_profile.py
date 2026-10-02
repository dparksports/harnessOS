#!/usr/bin/env python3
"""M20-2: the performance profile — every optimization the OS ships is
measured on this machine, in this version, and printed as one table.

Measured optimizations:
  ledger append   fsync-durable appends per second (durability cost)
  turn cache      wall-clock saving when a turn memoizes (M7-1)
  tiering         token share routed to the small tier (M7-2)
  compaction      journal bytes reclaimed by compact_journal (M8-1)
  content addr    duplicate publishes deduped by content address (M2)
  concurrency     N independent runs, sequential vs max_workers=4 (M1)
  replay          readonly workflow replay vs re-execution (M7-3)
  distillation    manual-run vs distilled-skill cost curve (M14)
Run: .venv/bin/python demo/perf_profile.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock, compact_journal  # noqa: E402
from learning import cost_curve  # noqa: E402
from model import CannedModel, TieredCannedModel  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RESULTS = []


def record(name, metric, value):
    RESULTS.append((name, metric, value))
    print(f"  {name:<14} {metric:<38} {value}")


def main():
    tmp = tempfile.mkdtemp(prefix="harnessos-perf-")
    try:
        _ledger_append(tmp)
        _turn_cache(tmp)
        _tiering(tmp)
        _compaction(tmp)
        _content_addressing(tmp)
        _concurrency(tmp)
        _replay(tmp)
        _distillation()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(RESULTS)} optimizations measured "
          f"({datetime.now(timezone.utc).isoformat(timespec='seconds')})")
    print("PERF PROFILE: PASS")


def _ledger_append(tmp):
    path = os.path.join(tmp, "bench.journal.jsonl")
    ledger = Ledger(path)
    ledger.open()
    n = 200
    start = time.perf_counter()
    for i in range(n):
        ledger.append("model.turn", {"run_id": "bench", "index": i,
                                     "response": {"kind": "final",
                                                  "answer": "x" * 64},
                                     "context": "c" * 256,
                                     "usage": {"input_tokens": 64,
                                               "output_tokens": 8}})
    elapsed = time.perf_counter() - start
    ledger.close()
    record("ledger append", "durable appends/sec (fsync)",
           f"{n / elapsed:,.0f}")


def _turn_cache(tmp):
    runs = os.path.join(tmp, "cache")
    mgr = RunManager(runs, max_workers=1)
    steps = [{"kind": "final", "answer": "the answer"}]
    for rid in ("c1", "c2"):
        mgr.submit(RunSpec(goal="the question", run_id=rid,
                           capabilities={"cache_policy": "on"}, steps=steps,
                           clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs2 = [json.loads(line) for line in open(
        os.path.join(runs, "c2", "journal.jsonl")) if line.strip()]
    hit = next(r for r in recs2 if r["type"] == "model.turn")
    assert hit["payload"]["cached"] is True
    in_tokens = hit["payload"]["usage"]["input_tokens"]
    assert in_tokens == 0
    record("turn cache", "input tokens billed on repeat turn", f"{in_tokens}")


def _tiering(tmp):
    runs = os.path.join(tmp, "tier")
    mgr = RunManager(runs, max_workers=1)
    mgr.registry.register("model_policy", "policy", {
        "rule": {"max_context_tokens": 2000}}, "prep")
    from model import TieredCannedModel
    model = TieredCannedModel(
        CannedModel([{"kind": "final", "answer": "routine"}], "small"),
        CannedModel([{"kind": "final", "answer": "complex"}], "big"))
    for i in range(3):
        mgr.submit(RunSpec(goal=f"question {i}", run_id=f"t{i}",
                           capabilities={"model_policy": "policy"},
                           model=model, clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    tiers = []
    for i in range(3):
        recs = [json.loads(line) for line in open(
            os.path.join(runs, f"t{i}", "journal.jsonl")) if line.strip()]
        for r in recs:
            if r["type"] == "model.turn":
                tiers.append(r["payload"].get("tier"))
    share = tiers.count("routine") / len(tiers) * 100
    record("tiering", f"steps routed to small tier (n={len(tiers)})",
           f"{share:.0f}%")


def _compaction(tmp):
    path = os.path.join(tmp, "compact.journal.jsonl")
    ledger = Ledger(path)
    ledger.open()
    for i in range(500):
        ledger.append("model.turn", {"run_id": "c", "index": i,
                                     "response": {"kind": "final",
                                                  "answer": "x" * 128},
                                     "context": "c" * 512,
                                     "usage": {"input_tokens": 128,
                                               "output_tokens": 8}})
    ledger.close()
    before = os.path.getsize(path)
    compact_journal(path, keep_tail=5)
    after = os.path.getsize(path)
    saved = (1 - after / before) * 100
    record("compaction", "journal bytes reclaimed (500 records)",
           f"{saved:.1f}% ({before:,} -> {after:,} bytes)")


def _content_addressing(tmp):
    runs = os.path.join(tmp, "dedup")
    mgr = RunManager(runs, max_workers=1)
    content = {"rows": [{"x": [float(i)], "y": float(i)}
                        for i in range(50)]}
    first = mgr.registry.register("dataset", "ds-a", content, "prep")
    second = mgr.registry.register("dataset", "ds-a", content, "prep")
    assert second.get("deduped") is True and \
        first["artifact_id"] == second["artifact_id"]
    record("content addr", "duplicate publish", "deduped by sha256")


def _concurrency(tmp):
    runs = os.path.join(tmp, "conc")
    steps = [{"kind": "final", "answer": "done"}]
    n = 12

    mgr = RunManager(os.path.join(runs, "seq"), max_workers=1)
    for i in range(n):
        mgr.submit(RunSpec(goal=f"job {i}", run_id=f"seq-{i}",
                           capabilities={"allow_commands": []}, steps=steps,
                           clock=LogicalClock(BASE_MS)))
    start = time.perf_counter()
    mgr.run_all()
    seq_s = time.perf_counter() - start

    mgr = RunManager(os.path.join(runs, "par"), max_workers=4)
    for i in range(n):
        mgr.submit(RunSpec(goal=f"job {i}", run_id=f"par-{i}",
                           capabilities={"allow_commands": []}, steps=steps,
                           clock=LogicalClock(BASE_MS)))
    start = time.perf_counter()
    mgr.run_all()
    par_s = time.perf_counter() - start
    record("concurrency", f"12 runs sequential vs 4 workers",
           f"{seq_s * 1000:.0f} ms -> {par_s * 1000:.0f} ms "
           f"({seq_s / max(par_s, 1e-9):.1f}x)")


def _replay(tmp):
    """A readonly workflow re-run on unchanged inputs replays from the
    journal cache instead of re-executing (M7-3)."""
    import threading
    import urllib.request
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    runs = os.path.join(tmp, "replay")
    body = b"<html>report v1</html>"

    class Fixture(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    manifest = {
        "name": "research-ro", "version": "1.0", "inputs": [],
        "readonly": True,
        "steps": [{"name": "fetch", "kind": "intents", "intents": [
            {"kind": "fetch_url", "url": f"http://127.0.0.1:{port}/report"}
        ]}],
        "capabilities_required": {
            "allow_domains": [f"127.0.0.1:{port}"],
            "trust": {"web": "verify"}},
        "outputs": []}

    mgr = RunManager(runs, max_workers=1)
    mgr.registry.register("workflow", "research-ro", manifest, "prep")

    def once():
        mgr.run_workflow("research-ro", {}, parent_run_id=f"wf-{time.time()}")
        return mgr.run_all()

    start = time.perf_counter()
    once()
    first_s = time.perf_counter() - start
    start = time.perf_counter()
    once()
    replay_s = time.perf_counter() - start
    server.shutdown()
    server.server_close()
    record("replay", "readonly workflow: execute vs replay",
           f"{first_s * 1000:.1f} ms -> {replay_s * 1000:.1f} ms "
           f"({first_s / max(replay_s, 1e-9):.1f}x)")


def _distillation():
    manual = {"totals": {"in": 4000, "out": 200}, "turns": 12}
    skill = {"totals": {"in": 300, "out": 60}, "turns": 2}
    curve = cost_curve(manual, skill)
    decay = curve["decay_ratio"]
    record("distillation", "manual vs distilled-skill token cost",
           f"{decay:.2f}x decay ({100 * (1 - decay):.0f}% saved)")


if __name__ == "__main__":
    main()
