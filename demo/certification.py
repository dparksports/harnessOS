#!/usr/bin/env python3
"""M26 demo: the certification harness — the vendor path is certified,
or the OS explicitly refuses to certify it.

Checks (each leaves journal evidence):
  C1  turn        a provider turn parses, reports usage and cost
  C2  retry       a transient failure is retried and recovers
                  (simulated mode only — a real vendor cannot be scripted)
  C3  judge       the LLM judge returns a verdict with its mode journaled
  C4  governed    a full agent run with the provider behind the monitor
  C5  park        a provider-model run parks on an event and resumes

Mode: LIVE when HARNESSOS_BASE_URL + HARNESSOS_API_KEY are set, else
SIMULATED against a local deterministic fixture. Verdict:
  CERTIFIED   — every check passed; journal references printed
  REFUSED     — the first failed check is named; exit 2
Run: .venv/bin/python demo/certification.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def _body(content, usage=None):
    b = {"choices": [{"message": {"content": json.dumps(content)}}]}
    if usage:
        b["usage"] = usage
    return b


class CertProvider(BaseHTTPRequestHandler):
    """Deterministic vendor stand-in: intent until an effect exists,
    then final; one scripted 503 per fresh process for the retry check
    (path /flaky)."""

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        text = ""
        try:
            messages = json.loads(
                self.rfile.read(length)).get("messages", [])
            text = messages[-1]["content"]
        except (ValueError, IndexError):
            pass
        if "/flaky" in self.path:
            if not getattr(self.server, "flaked", False):
                self.server.flaked = True
                self.send_response(503)
                self.end_headers()
                return
            body = json.dumps(_body({"kind": "final", "answer": "recovered"},
                                    {"prompt_tokens": 10,
                                     "completion_tokens": 4})).encode()
        elif "[RESULTS]" not in text:
            body = json.dumps(_body(
                {"kind": "intent", "intent": {
                    "kind": "write_file", "path": "cert.txt",
                    "content": "certified write"}},
                {"prompt_tokens": 88, "completion_tokens": 22})).encode()
        else:
            body = json.dumps(_body(
                {"kind": "final", "answer": "certification run done"},
                {"prompt_tokens": 64, "completion_tokens": 12})).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Certification:
    def __init__(self):
        self.results = []
        self.mode = "LIVE" if (os.environ.get("HARNESSOS_BASE_URL")
                               and os.environ.get("HARNESSOS_API_KEY")) \
            else "SIMULATED"
        self.fixture = None
        self.base_url = None
        if self.mode == "LIVE":
            self.base_url = os.environ["HARNESSOS_BASE_URL"]
        else:
            self.fixture = ThreadingHTTPServer(("127.0.0.1", 0),
                                               CertProvider)
            self.base_url = f"http://127.0.0.1:{self.fixture.server_address[1]}"
            threading.Thread(target=self.fixture.serve_forever,
                             daemon=True).start()
        self.runs = tempfile.mkdtemp(prefix="harnessos-cert-")
        self.mgr = RunManager(self.runs, max_workers=1)

    def base(self):
        return self.base_url

    def check(self, cid, name, fn):
        try:
            evidence = fn()
            self.results.append((cid, name, True, evidence))
            print(f"  C{cid}  {name:<10} PASS — {evidence}")
            return True
        except Exception as e:  # noqa: BLE001 — certification reports
            self.results.append((cid, name, False, str(e)))
            print(f"  C{cid}  {name:<10} FAIL — {e}")
            return False

    # -- checks ------------------------------------------------------

    def c1_turn(self):
        from model import OpenAICompatModel
        model = OpenAICompatModel(base_url=self.base(), api_key="k",
                                  model_name="cert",
                                  pricing={"input_per_1k": 0.5,
                                           "output_per_1k": 1.5})
        response = model.turn(0, "[GOAL]\nwrite a file")
        assert response.get("kind") in ("intent", "final"), response
        usage = model.last_usage
        assert usage["input_tokens"] > 0 and "cost_usd" in usage, usage
        return (f"{response['kind']} turn, "
                f"{usage['input_tokens']}+{usage['output_tokens']} tokens, "
                f"${usage['cost_usd']:.4f}")

    def c2_retry(self):
        if self.mode == "LIVE":
            return "skipped in LIVE mode (a real vendor cannot be scripted)"
        import requests
        from model import OpenAICompatModel
        url = self.base()
        requests.post(f"{url}/flaky", json={"messages": [
            {"role": "user", "content": "reset"}]}, timeout=5)
        model = OpenAICompatModel(base_url=f"{url}/flaky", api_key="k",
                                  model_name="cert", retry_backoff=0.01)
        response = model.turn(0, "retry me")
        assert response["answer"] == "recovered", response
        return "503 -> retried -> recovered"

    def c3_judge(self):
        from verifiers import llm_judge
        if self.mode == "SIMULATED":
            os.environ["HARNESSOS_LLM_VERIFIER_BASE_URL"] = self.base()
        try:
            verdict = llm_judge({}, "content to judge")
        finally:
            if self.mode == "SIMULATED":
                os.environ.pop("HARNESSOS_LLM_VERIFIER_BASE_URL", None)
        mode = verdict["details"].get("mode")
        assert verdict["verdict"] in ("pass", "quarantined"), verdict
        return f"verdict {verdict['verdict']} (mode: {mode})"

    def c4_governed(self):
        from agent import Agent
        from model import OpenAICompatModel
        run_dir = os.path.join(self.runs, "cert-agent")
        os.makedirs(run_dir, exist_ok=True)
        model = OpenAICompatModel(base_url=self.base(), api_key="k",
                                  model_name="cert")
        agent = Agent(journal_path=os.path.join(run_dir, "journal.jsonl"),
                      run_id="cert-agent", goal="certification",
                      capabilities={"allow_commands": []}, model=model,
                      workspace=os.path.join(run_dir, "workspace"))
        agent.run()
        recs = agent.journal.records
        verify_chain(recs)
        assert any(r["type"] == "effect.executed" for r in recs), \
            "the provider's intent never executed"
        assert any(r["type"] == "run.finished" for r in recs)
        return "intent admitted + executed behind the monitor; chain verified"

    def c5_park(self):
        from model import CannedModel
        from scheduler import RunSpec
        spec = RunSpec(goal="park and resume", run_id="cert-park",
                       capabilities={"allow_commands": []},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "run.wait", "event": "cert-go"}},
                           {"kind": "final", "answer": "cert resumed"}],
                       clock=LogicalClock(BASE_MS))
        self.mgr.submit(spec)
        self.mgr.run_all()
        assert self.mgr.parked_runs().get("cert-park") == "cert-go"
        self.mgr.resume_event("cert-go")
        outcomes = self.mgr.run_all()
        assert outcomes.get("cert-park") == "finished", outcomes
        return "parked, resumed by event, finished"

    # -- verdict -----------------------------------------------------

    def run(self):
        print(f"vendor certification — mode: {self.mode}")
        if self.mode == "SIMULATED":
            print(f"  (provider stand-in: {self.base()} — set "
                  f"HARNESSOS_BASE_URL + HARNESSOS_API_KEY to certify LIVE)")
        self.check(1, "turn", self.c1_turn)
        self.check(2, "retry", self.c2_retry)
        self.check(3, "judge", self.c3_judge)
        self.check(4, "governed", self.c4_governed)
        self.check(5, "park", self.c5_park)
        failed = [(cid, name, ev) for cid, name, ok, ev in self.results
                  if not ok]
        if failed:
            cid, name, ev = failed[0]
            print(f"REFUSED TO CERTIFY: C{cid} {name} failed ({ev})")
            print("CERTIFICATION: FAIL")
            self._cleanup()
            sys.exit(2)
        sysj = [json.loads(l) for l in open(
            os.path.join(self.runs, "system.journal.jsonl")) if l.strip()]
        verify_chain(sysj)
        print(f"evidence: {len(sysj)} system records verified; "
              f"run journals under {self.runs}")
        print(f"CERTIFIED (mode: {self.mode})")
        print("CERTIFICATION: PASS")
        self._cleanup()

    def _cleanup(self):
        if self.fixture is not None:
            self.fixture.shutdown()
            self.fixture.server_close()
        shutil.rmtree(self.runs, ignore_errors=True)


if __name__ == "__main__":
    Certification().run()
