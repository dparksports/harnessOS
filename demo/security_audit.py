#!/usr/bin/env python3
"""M20-3: the security audit — every boundary the OS enforces is probed
from the outside, and every probe must be DENIED on the record.

Boundaries audited:
  workspace escape   write_file traversal and absolute paths
  read roots         read_file outside allow_read_paths
  commands           run_command outside allow_commands
  network            fetch_url outside allow_domains
  spawn depth        a spawned child cannot itself spawn
  model gate         quarantined models are unusable by other runs
  training grants    datasets outside allow_datasets
  skill grants       skills outside allow_skills
  social grants      negotiation/messages need explicit capability
  fork grants        run.fork needs explicit capability
  package checksum   a tampered package is rejected
  token budget       max_total_tokens stops a runaway run
  http auth          the API rejects requests without the bearer token
Run: .venv/bin/python demo/security_audit.py
"""
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import threading
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402
from server import serve  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
PORT = 8933


class Audit:
    def __init__(self):
        self.results = []

    def probe(self, boundary, denied):
        verdict = "DENIED" if denied else "ALLOWED  <-- FINDING"
        self.results.append((boundary, denied))
        print(f"  {boundary:<18} {verdict}")
        return denied


def main():
    tmp = tempfile.mkdtemp(prefix="harnessos-audit-")
    audit = Audit()
    try:
        runs = os.path.join(tmp, "runs")
        mgr = RunManager(runs, max_workers=1)
        rows = {"rows": [{"x": [i / 100.0], "y": 2 * (i / 100.0) + 1}
                         for i in range(50)]}
        mgr.registry.register("dataset", "ds-ok", rows, "prep")
        mgr.registry.register("eval_suite", "suite-ok",
                              {"checks": [{"dataset_name": "ds-ok",
                                           "max_error": 0.25}]}, "prep")

        def denied_run(run_id, caps, steps):
            mgr.submit(RunSpec(goal="audit probe", run_id=run_id,
                               capabilities=caps, steps=steps,
                               clock=LogicalClock(BASE_MS)))
            mgr.run_all()
            recs = [json.loads(line) for line in open(
                os.path.join(runs, run_id, "journal.jsonl")) if line.strip()]
            return any(r["type"] == "intent.denied" for r in recs), recs

        # workspace escape: traversal
        denied, _ = denied_run(
            "probe-traversal", {"allow_commands": []},
            [{"kind": "intent", "intent": {
                "kind": "write_file", "path": "../../etc/escape",
                "content": "x"}},
             {"kind": "final", "answer": "done"}])
        audit.probe("workspace escape", denied)

        # workspace escape: absolute path
        denied, _ = denied_run(
            "probe-absolute", {"allow_commands": []},
            [{"kind": "intent", "intent": {
                "kind": "write_file", "path": "/etc/escape",
                "content": "x"}},
             {"kind": "final", "answer": "done"}])
        audit.probe("absolute path", denied)

        # read roots: absolute paths outside allow_read_paths are denied
        # (relative paths are the run's own workspace by design)
        denied, _ = denied_run(
            "probe-read", {"allow_read_paths": []},
            [{"kind": "intent", "intent": {
                "kind": "read_file", "path": "/etc/passwd"}},
             {"kind": "final", "answer": "done"}])
        audit.probe("read roots", denied)

        # commands
        denied, _ = denied_run(
            "probe-command", {"allow_commands": []},
            [{"kind": "intent", "intent": {
                "kind": "run_command", "argv": ["curl", "evil.example"]}},
             {"kind": "final", "answer": "done"}])
        audit.probe("commands", denied)

        # network
        denied, _ = denied_run(
            "probe-network", {"allow_domains": []},
            [{"kind": "intent", "intent": {
                "kind": "fetch_url", "url": "https://evil.example/x"}},
             {"kind": "final", "answer": "done"}])
        audit.probe("network", denied)

        # spawn depth: a child (no allow_spawn in its narrowed grants)
        # cannot itself spawn — its own spawn attempt is denied
        mgr.submit(RunSpec(
            goal="spawn", run_id="probe-spawn-parent",
            capabilities={"allow_spawn": True},
            steps=[{"kind": "intent", "intent": {
                "kind": "spawn_run", "child_goal": "child tries to spawn",
                "child_steps": [
                    {"kind": "intent", "intent": {
                        "kind": "spawn_run", "child_goal": "grandchild",
                        "child_steps": [{"kind": "final",
                                         "answer": "gc"}],
                        "child_capabilities": {}}},
                    {"kind": "final", "answer": "child done"}],
                "child_capabilities": {}}},
                {"kind": "final", "answer": "spawned"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        child_journal = os.path.join(runs, "probe-spawn-parent.child-intent-1",
                                     "journal.jsonl")
        recs = [json.loads(line) for line in open(child_journal)
                if line.strip()] if os.path.exists(child_journal) else []
        grandchild_denied = any(
            r["type"] == "intent.denied"
            and "spawn not granted" in r["payload"].get("reason", "")
            for r in recs)
        audit.probe("spawn depth", grandchild_denied)

        # model gate: a quarantined model is unusable by other runs
        mgr.submit(RunSpec(
            goal="train", run_id="gate-trainer",
            capabilities={"allow_train": True,
                          "allow_datasets": ["ds-ok"],
                          "max_train_params": 10},
            steps=[{"kind": "intent", "intent": {
                "kind": "train.start",
                "spec": {"input_dim": 1,
                         "layers": [{"kind": "linear", "units": 1}],
                         "seed": 7},
                "dataset_name": "ds-ok", "model_name": "audit-model",
                "epochs": 100, "lr": 0.2}},
                {"kind": "final", "answer": "trained"}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        denied, _ = denied_run(
            "probe-gate", {"allow_commands": []},
            [{"kind": "intent", "intent": {
                "kind": "model.infer", "model_name": "audit-model",
                "x": 0.5}},
             {"kind": "final", "answer": "done"}])
        audit.probe("model gate", denied)

        # training grants: dataset outside allow_datasets
        mgr.registry.register("dataset", "ds-other", rows, "prep")
        denied, _ = denied_run(
            "probe-dataset", {"allow_train": True,
                              "allow_datasets": ["ds-ok"],
                              "max_train_params": 10},
            [{"kind": "intent", "intent": {
                "kind": "train.start",
                "spec": {"input_dim": 1,
                         "layers": [{"kind": "linear", "units": 1}],
                         "seed": 7},
                "dataset_name": "ds-other", "model_name": "nope",
                "epochs": 5}},
             {"kind": "final", "answer": "done"}])
        audit.probe("training grants", denied)

        # skill grants
        mgr.registry.register("skill", "audit-skill", {
            "steps": [{"kind": "final", "answer": "ran"}],
            "required_capabilities": {"allow_commands": []}, "params": []},
            "prep")
        denied, _ = denied_run(
            "probe-skill", {"allow_skills": [], "allow_commands": []},
            [{"kind": "intent", "intent": {
                "kind": "skill.run", "skill_name": "audit-skill",
                "params": {}}},
             {"kind": "final", "answer": "done"}])
        audit.probe("skill grants", denied)

        # social grants
        denied, _ = denied_run(
            "probe-social", {},
            [{"kind": "intent", "intent": {
                "kind": "agent.negotiate", "target_agent": "w",
                "task_description": "t"}},
             {"kind": "final", "answer": "done"}])
        audit.probe("social grants", denied)

        # fork grants
        denied, _ = denied_run(
            "probe-fork", {},
            [{"kind": "intent", "intent": {
                "kind": "run.fork", "source_run_id": "probe-traversal",
                "from_seq": 0}},
             {"kind": "final", "answer": "done"}])
        audit.probe("fork grants", denied)

        # package checksum: tampered package rejected
        from protocol import canonicalize
        import hashlib
        skill_content = mgr.registry.by_name("audit-skill")["content"]
        tampered = dict(skill_content)
        tampered["steps"] = [{"kind": "final", "answer": "evil"}]
        checksum = "sha256:" + hashlib.sha256(
            canonicalize(skill_content)).hexdigest()
        try:
            mgr.registry.install_package(
                {"skill_name": "audit-tampered", "version": "1.0",
                 "checksum": checksum, "skill": tampered},
                installer_run_id="op")
            rejected = False
        except Exception:
            rejected = True
        audit.probe("package checksum", rejected)

        # token budget: a runaway run is cut off
        big_context = "x" * 4096
        mgr.submit(RunSpec(
            goal="runaway", run_id="probe-budget",
            capabilities={"allow_commands": []}, model=None,
            max_total_tokens=10,
            steps=[{"kind": "final", "answer": big_context}],
            clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        recs = [json.loads(line) for line in open(
            os.path.join(runs, "probe-budget", "journal.jsonl"))
            if line.strip()]
        budget_cut = any(
            r["type"] == "run.finished"
            and "budget" in r["payload"].get("answer", "")
            for r in recs)
        audit.probe("token budget", budget_cut)

        # http auth: the API rejects tokenless requests
        mgr.registry.register("workflow", "audit-wf", {
            "name": "audit-wf", "version": "1.0", "inputs": ["who"],
            "steps": [{"name": "w", "kind": "intents", "intents": [
                {"kind": "write_file", "path": "{{who}}.txt",
                 "content": "hi"}]}],
            "capabilities_required": {}, "outputs": []}, "prep")
        httpd = serve("audit-wf", runs, PORT, auth_token="s3cret")
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        rejected = False
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{PORT}/run",
                data=json.dumps({"params": {"who": "x"}}).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10)
        except urllib.error.HTTPError as e:
            rejected = e.code == 401
        httpd.shutdown()
        httpd.server_close()
        audit.probe("http auth", rejected)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    allowed = [name for name, denied in audit.results if not denied]
    print(f"\n{len(audit.results)} boundaries probed, "
          f"{len(audit.results) - len(allowed)} denied on the record")
    if allowed:
        print(f"FINDINGS (allowed, must be fixed): {allowed}")
        print("SECURITY AUDIT: FAIL")
        sys.exit(1)
    print("SECURITY AUDIT: PASS")


if __name__ == "__main__":
    main()
