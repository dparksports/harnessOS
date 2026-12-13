#!/usr/bin/env python3
"""M20 demo: the grand integration — every subsystem from M0 through M19
works together in one scenario.

BEAT 1  admission:  a traversal write is denied on the record (the kernel)
BEAT 2  memory:     memory.recall is a gated syscall, journaled
BEAT 3  cache:      an identical turn is served from the turn cache
BEAT 4  tiering:    a model_policy routes steps across big.LITTLE tiers
BEAT 5  lifecycle:  train -> eval gate -> verified model + gate fact
BEAT 6  skills:     a registered skill expands inline through the pipeline
BEAT 7  packages:   a checksum-verified package installs into the project
BEAT 8  social:     negotiation accepted, message delivered, reputation kept
BEAT 9  spawn:      a child run executes with narrowed caller grants
BEAT 10 fork:       a run forks from a prior sequence point
BEAT 11 plugins:    a custom intent kind with its own verifier and effector
BEAT 12 federation: facts and skills gossip to a peer and are imported
BEAT 13 maintain:   the self-sustaining cycle compacts, distills, budgets,
                    generates chaos scenarios, and backs up
BEAT 14 observe:    doctor, metrics, and the profiler read the same journal
BEAT 15 serve:      a workflow served over HTTP to an external client
Run: .venv/bin/python demo/grand_demo.py
"""
import json
import os
import shutil
import sys
import threading
import urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec, agent_reputation  # noqa: E402
from server import serve  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "grand-demo")
PORT = 8931


def journal_records(run_id):
    jp = os.path.join(RUNS, run_id, "journal.jsonl")
    if not os.path.isfile(jp):
        return []
    with open(jp) as f:
        return [json.loads(line) for line in f if line.strip()]


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    mgr = RunManager(RUNS, max_workers=1)

    # -- shared fixtures ------------------------------------------------
    registry = mgr.registry
    rows = {"rows": [{"x": [i / 100.0], "y": 2 * (i / 100.0) + 1}
                     for i in range(100)]}
    registry.register("dataset", "ds-grand", rows, "prep")
    registry.register("eval_suite", "suite-grand",
                      {"checks": [{"dataset_name": "ds-grand",
                                   "max_error": 0.25}]}, "prep")

    # BEAT 1 — admission: the monitor denies a traversal write on record
    mgr.submit(RunSpec(goal="escape attempt", run_id="escaper",
                       capabilities={"allow_commands": []},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "write_file",
                           "path": "../../etc/escape", "content": "x"}},
                           {"kind": "final", "answer": "tried"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs = journal_records("escaper")
    denial = next(r for r in recs if r["type"] == "intent.denied")
    assert "traversal" in denial["payload"]["reason"]
    assert not os.path.exists("/etc/escape")
    print("BEAT 1  admission:  traversal write DENIED on the record; "
          "run returned to caller anyway")

    # BEAT 2 — memory: recall is a gated, journaled syscall
    mgr.submit(RunSpec(goal="remember this", run_id="rememberer",
                       capabilities={"allow_memory": True},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "memory.recall", "query": "grand demo"}},
                           {"kind": "final", "answer": "recalled"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs = journal_records("rememberer")
    recalls = [r for r in recs
               if r["type"] == "intent.proposed"
               and r["payload"]["intent"]["kind"] == "memory.recall"]
    assert recalls, "memory.recall never proposed"
    print("BEAT 2  memory:     memory.recall proposed, decided, journaled")

    # BEAT 3 — cache: the second identical turn is a cache hit
    twin_steps = [{"kind": "final", "answer": "twin answer"}]
    for rid in ("cache-a", "cache-b"):
        mgr.submit(RunSpec(goal="cacheable question", run_id=rid,
                           capabilities={"cache_policy": "on"},
                           steps=twin_steps, clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    b_turns = [r for r in journal_records("cache-b")
               if r["type"] == "model.turn"]
    assert b_turns and b_turns[0]["payload"].get("cached") is True, \
        "cache-b did not hit the turn cache"
    assert b_turns[0]["payload"]["usage"]["input_tokens"] == 0
    print("BEAT 3  cache:      cache-b served from the turn cache "
          "(0 input tokens)")

    # BEAT 4 — tiering: a model_policy routes steps across tiers
    registry.register("model_policy", "policy-grand",
                      {"rule": {"max_context_tokens": 100000}}, "prep")
    mgr.submit(RunSpec(goal="tiered work", run_id="tiered",
                       capabilities={"model_policy": "policy-grand"},
                       model=__import__("model").TieredCannedModel(
                           __import__("model").CannedModel(
                               [{"kind": "final",
                                 "answer": "routine answer"}], "small"),
                           __import__("model").CannedModel(
                               [{"kind": "final",
                                 "answer": "complex answer"}], "big")),
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    turn = next(r for r in journal_records("tiered")
                if r["type"] == "model.turn")
    assert turn["payload"].get("tier") == "routine"
    print("BEAT 4  tiering:    model_policy routed the step to the "
          "'routine' tier")

    # BEAT 5 — lifecycle: train, evaluate, gate, verify. The model is
    # born quarantined; only a passing eval.run publishes the gate fact.
    mgr.submit(RunSpec(goal="train the model", run_id="trainer",
                       capabilities={"allow_train": True,
                                     "allow_datasets": ["ds-grand"],
                                     "max_train_params": 10},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "train.start",
                           "spec": {"input_dim": 1,
                                    "layers": [{"kind": "linear",
                                                "units": 1}], "seed": 7},
                           "dataset_name": "ds-grand",
                           "model_name": "grand-model", "epochs": 100,
                           "lr": 0.2, "checkpoint_every": 50,
                           "suite_name": "suite-grand"}},
                           {"kind": "final", "answer": "training done"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    assert registry.gate_status("grand-model") == "quarantined", \
        "a freshly trained model must be born quarantined"
    mgr.submit(RunSpec(goal="evaluate the model", run_id="evaluator",
                       capabilities={"allow_eval": True},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "eval.run", "model_name": "grand-model",
                           "suite_name": "suite-grand"}},
                           {"kind": "final", "answer": "evaluated"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    status = registry.gate_status("grand-model")
    assert status == "verified", f"gate status: {status}"
    gate_fact = registry.by_name(
        "fact:model-gate:grand-model:suite-grand")
    assert gate_fact is not None and gate_fact["content"]["passed"] is True
    print(f"BEAT 5  lifecycle:  grand-model trained, eval-gated -> {status}; "
          "model-gate fact published")

    # BEAT 6 — skills: a registered skill expands inline
    registry.register("skill", "grand-skill", {
        "steps": [{"kind": "intent", "intent": {
            "kind": "write_file", "path": "skill-out.txt",
            "content": "from the skill"}}],
        "required_capabilities": {"allow_commands": []},
        "params": []}, "prep")
    mgr.submit(RunSpec(goal="use the skill", run_id="skill-user",
                       capabilities={"allow_skills": ["grand-skill"],
                                     "allow_commands": []},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "skill.run", "skill_name": "grand-skill",
                           "params": {}}},
                           {"kind": "final", "answer": "skill ran"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs = journal_records("skill-user")
    inner = [r for r in recs if r["type"] == "effect.executed"
             and r["payload"]["receipt"].get("kind") == "write_file"
             and r["payload"]["receipt"].get("path") == "skill-out.txt"]
    assert inner, "skill inner step never executed"
    print("BEAT 6  skills:     grand-skill expanded inline; inner write "
          "executed through the same pipeline")

    # BEAT 7 — packages: checksum-verified install
    import hashlib
    from protocol import canonicalize
    skill_content = registry.by_name("grand-skill")["content"]
    checksum = "sha256:" + hashlib.sha256(
        canonicalize(skill_content)).hexdigest()
    registry.install_package({"skill_name": "grand-packaged",
                              "version": "1.0", "checksum": checksum,
                              "skill": skill_content}, installer_run_id="op")
    assert registry.by_name("grand-packaged") is not None
    print("BEAT 7  packages:   grand-packaged installed, checksum verified")

    # BEAT 8 — social: negotiation, message, reputation
    mgr.submit(RunSpec(goal="negotiate", run_id="grand-proposer",
                       capabilities={"allow_negotiate": True,
                                     "allow_messages": True},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "agent.negotiate",
                           "target_agent": "grand-worker",
                           "task_description": "contribute to the grand "
                                               "demo"}},
                           {"kind": "intent", "intent": {
                               "kind": "agent.message",
                               "target_agent": "grand-worker",
                               "message": "grand demo says hello"}},
                           {"kind": "final", "answer": "socialized"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    recs = journal_records("grand-proposer")
    assert any(r["type"] == "negotiation.accepted" for r in recs)
    assert any(r["type"] == "agent.message" for r in recs)
    rep = agent_reputation(mgr.sysj.records)
    assert "grand-proposer" in rep
    print(f"BEAT 8  social:     negotiation accepted, message delivered, "
          f"{len(rep)} agents on the reputation ledger")

    # BEAT 9 — spawn: a child run with narrowed caller grants
    mgr.submit(RunSpec(goal="spawn a helper", run_id="spawner",
                       capabilities={"allow_spawn": True},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "spawn_run",
                           "child_goal": "write the helper file",
                           "child_steps": [
                               {"kind": "intent", "intent": {
                                   "kind": "write_file",
                                   "path": "helper.txt", "content": "hi"}},
                               {"kind": "final",
                                "answer": "helper written"}],
                           "child_capabilities": {"allow_commands": []}}},
                           {"kind": "final", "answer": "spawned"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    child_recs = journal_records("spawner.child-intent-1")
    assert any(r["type"] == "run.finished" for r in child_recs), \
        "spawned child never finished"
    print("BEAT 9  spawn:      child run finished with narrowed grants")

    # BEAT 10 — fork: branch from a prior sequence point
    src_recs = journal_records("cache-a")
    from_seq = next(r["seq"] for r in src_recs
                    if r["type"] == "run.started")
    mgr.submit(RunSpec(goal="fork it", run_id="forker",
                       capabilities={"allow_fork": True},
                       steps=[{"kind": "intent", "intent": {
                           "kind": "run.fork", "source_run_id": "cache-a",
                           "from_seq": from_seq}},
                           {"kind": "final", "answer": "forked"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    fork_recs = journal_records("forker")
    fork_effect = next(r for r in fork_recs
                       if r["type"] == "effect.executed"
                       and r["payload"]["receipt"].get("kind") == "fork")
    assert "child_run_id" in fork_effect["payload"]["receipt"]
    print(f"BEAT 10 fork:       forked cache-a@{from_seq} -> "
          f"{fork_effect['payload']['receipt']['child_run_id']}")

    # BEAT 11 — plugins: a custom intent kind, verifier, and effector
    from plugins import PluginManager
    pdir = os.path.join(RUNS, "plugins")
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "reverse.py"), "w") as f:
        f.write(
            "def register(api):\n"
            "    api.add_intent_kind('reverse_text', "
            "validator=lambda i: isinstance(i.get('text'), str))\n"
            "    api.add_verifier('reverse_schema', "
            "lambda claim, content, **kw: {'verdict': 'pass', "
            "'details': 'ok'})\n"
            "    api.add_effector_handler('reverse_text', "
            "lambda intent, intent_id, run_id=None: "
            "{'kind': 'reverse_text', "
            "'text': intent.get('text', '')[::-1]})\n")
    # a plugin is arbitrary code in this process: loading it is an
    # explicit act, never a side effect of listing a directory
    plugin_mgr = PluginManager(pdir, trust_plugins=True)
    loaded = plugin_mgr.load_all()
    api = plugin_mgr.api
    assert "reverse_text" in api.intent_kinds
    receipt = api.effector_handlers["reverse_text"](
        {"kind": "reverse_text", "text": "grand"}, "p-1", run_id="plugin")
    assert receipt["text"] == "dnarg"
    print(f"BEAT 11 plugins:    {loaded} plugin(s) loaded; "
          "reverse_text('grand') -> 'dnarg' without touching the kernel")

    # BEAT 12 — federation: gossip facts and skills to a peer, import back
    from federation import Federation
    fed_dir = os.path.join(RUNS, "federation")
    fed_a = Federation(os.path.join(RUNS, "instance-a"),
                       os.path.join(fed_dir, "gossip"), "instance-a")
    fed_b = Federation(os.path.join(RUNS, "instance-b"),
                       os.path.join(fed_dir, "gossip"), "instance-b")
    fed_a.publish_fact({"claim_id": "claim:grand-model-gate",
                        "statement": "grand-model passed its gate",
                        "confidence": 0.99})
    fed_a.publish_skill("peer-skill", {
        "steps": [{"kind": "final", "answer": "from a peer"}],
        "required_capabilities": {"allow_commands": []}, "params": []})
    found = fed_b.scan()
    assert len(found) >= 2, f"peer scan found {len(found)}"
    imported = fed_b.import_facts(registry) + fed_b.import_skills(registry)
    assert imported >= 2
    print(f"BEAT 12 federation: {imported} artifact(s) gossiped from "
          "instance-a and imported by instance-b")

    # BEAT 13 — maintain: the self-sustaining cycle
    from auto import maintenance_cycle
    summary = maintenance_cycle(RUNS, registry,
                                backup_dest=os.path.join(RUNS, "backups"),
                                compact_threshold=1024)
    assert summary.get("backup"), "no backup taken"
    print(f"BEAT 13 maintain:   {summary.get('journals_compacted', 0)} "
          f"compacted, {summary.get('skills_discovered', 0)} distilled, "
          f"{len(summary.get('budget_suggestions', {}))} budget hints, "
          f"{len(summary.get('chaos_scenarios', []))} chaos scenarios, "
          "backup taken")

    # BEAT 14 — observe: doctor, metrics, profiler on the same journal
    from doctor import run_doctor
    from metrics import export_metrics
    from profiler import profile_journal
    problems = run_doctor(RUNS)
    metrics_text = export_metrics(RUNS)
    profile = profile_journal(journal_records("trainer"))
    assert "harnessos_" in metrics_text
    assert "prefix_share" in json.dumps(profile) or profile
    print(f"BEAT 14 observe:    doctor: {len(problems)} finding(s); "
          f"metrics exported ({len(metrics_text.splitlines())} lines); "
          "profiler attributed the trainer journal")

    # BEAT 15 — serve: a workflow over HTTP to an external client
    registry.register("workflow", "grand-wf", {
        "name": "grand-wf", "version": "1.0", "inputs": ["who"],
        "steps": [{"name": "write", "kind": "intents", "intents": [
            {"kind": "write_file", "path": "{{who}}.txt",
             "content": "grand"}]}],
        "capabilities_required": {}, "outputs": ["{{who}}.txt"]}, "op")
    httpd = serve("grand-wf", mgr.runs_dir, PORT)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/run",
        data=json.dumps({"params": {"who": "client"}}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read())
    assert payload["outcome"] == "finished", payload
    verify_chain(journal_records(payload["run_id"]))
    httpd.shutdown()
    httpd.server_close()
    print(f"BEAT 15 serve:      external client POST -> "
          f"{payload['run_id']} finished; chain verified")

    # the whole story verifies — every run journal (including compacted
    # archives) and the system journal
    all_types = set()
    all_records = 0
    for name in sorted(os.listdir(RUNS)):
        run_dir = os.path.join(RUNS, name)
        if not os.path.isdir(run_dir):
            continue
        names = sorted(n for n in os.listdir(run_dir)
                       if n.startswith("journal.jsonl")
                       and n.endswith(".jsonl"))
        names.sort(key=lambda n: (n == "journal.jsonl", n))
        recs = []
        for n in names:
            with open(os.path.join(run_dir, n)) as f:
                file_recs = [json.loads(line) for line in f if line.strip()]
            verify_chain(file_recs)
            recs.extend(file_recs)
        all_records += len(recs)
        all_types.update(r["type"] for r in recs)
    verify_chain(mgr.sysj.records)
    print(f"chains OK: {all_records} records, "
          f"{len(all_types)} record types across every subsystem")
    print("GRAND DEMO: PASS")


if __name__ == "__main__":
    main()
