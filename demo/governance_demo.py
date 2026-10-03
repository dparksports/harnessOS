#!/usr/bin/env python3
"""M25 demo: the governance pack — policy as declarative, self-tested,
explainable artifacts.

BEAT 1  publish:   a strict pack proves its own vectors and is registered
BEAT 2  govern:    a run under the pack — a rule-fired denial, on the record
BEAT 3  refuse:    a broken pack fails its own vectors and is never born
BEAT 4  travel:    the pack crosses the checksum-verified export->install
                   bridge into a second project
BEAT 5  explain:   WHY, reconstructed from the journal — pack, rule, text
Run: .venv/bin/python demo/governance_demo.py
"""
import json
import os
import shutil
import sys
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
RUNS = os.path.join(REPO, "runs", "governance-demo")

CURL = {"kind": "run_command", "argv": ["curl", "https://x.example"]}
STRICT = {
    "rules": [
        {"match": {"kind": "run_command",
                   "where": [{"field": "argv", "op": "contains",
                              "value": "curl"}]},
         "decision": "deny",
         "reason": "outbound curl is forbidden by the strict pack"},
        {"match": {"kind": "write_file",
                   "where": [{"field": "path", "op": "startswith",
                              "value": "etc/"}]},
         "decision": "ask", "reason": "suspicious write location"},
    ],
    "vectors": [
        {"intent": CURL, "expect": "deny"},
        {"intent": {"kind": "write_file", "path": "out.txt",
                    "content": "x"}, "expect": "default"},
        {"intent": {"kind": "write_file", "path": "etc/passwd",
                    "content": "x"}, "expect": "ask"},
    ],
}


def main():
    shutil.rmtree(RUNS, ignore_errors=True)
    mgr = RunManager(RUNS, max_workers=1)

    # BEAT 1 — publish: the pack proves its own vectors at birth
    mgr.registry.register("policy", "strict", STRICT, "prep")
    assert mgr.registry.by_name("strict") is not None
    print(f"BEAT 1  publish:   'strict' registered — "
          f"{len(STRICT['rules'])} rules, "
          f"{len(STRICT['vectors'])} vectors passed")

    # BEAT 2 — govern: the pack's deny wins even when the capability
    # would allow the command; the reason names pack and rule
    mgr.submit(RunSpec(goal="fetch the report", run_id="governed",
                       capabilities={"policy_pack": "strict",
                                     "allow_commands": ["curl"]},
                       steps=[{"kind": "intent", "intent": CURL},
                              {"kind": "final", "answer": "done"}],
                       clock=LogicalClock(BASE_MS)))
    mgr.run_all()
    denial = next(r for r in [json.loads(l) for l in open(
        os.path.join(RUNS, "governed", "journal.jsonl")) if l.strip()]
        if r["type"] == "intent.denied")
    assert "policy 'strict' rule 0" in denial["payload"]["reason"]
    print(f"BEAT 2  govern:    curl DENIED despite the capability grant — "
          f"'{denial['payload']['reason']}'")

    # BEAT 3 — refuse: a pack whose vectors lie is never born
    import copy
    liar = copy.deepcopy(STRICT)
    liar["vectors"][0]["expect"] = "admit"
    try:
        mgr.registry.register("policy", "liar", liar, "prep")
        raise SystemExit("a lying pack was published —FAIL")
    except ValueError as e:
        print(f"BEAT 3  refuse:    the lying pack was refused at birth "
              f"({e})")

    # BEAT 4 — travel: the verified pack crosses projects
    from policy import export_policy, install_policy
    other = RunManager(os.path.join(RUNS, "peer"), max_workers=1)
    package = export_policy(mgr.registry, "strict")
    install_policy(other.registry, package, "bridge")
    assert other.registry.by_name("strict")["content"] == STRICT
    print("BEAT 4  travel:    checksum-verified install into the peer "
          "project; vectors re-validated on arrival")

    # BEAT 5 — explain: WHY, from the journal alone
    from policy import explain_decision
    records = [json.loads(l) for l in open(
        os.path.join(RUNS, "governed", "journal.jsonl")) if l.strip()]
    why = explain_decision(records, "governed", "intent-1",
                           registry=mgr.registry)
    assert why["decision"] == "deny"
    assert why["source"]["type"] == "policy-rule"
    rule = why["source"]["rule"]
    print("BEAT 5  explain:   intent run_command curl -> DENY")
    print(f"          source: policy {why['source']['pack']!r} "
          f"rule {why['source']['rule_index']}")
    print(f"          rule:   {rule['reason']} "
          f"(match {json.dumps(rule['match'])})")
    print(f"          caps:   the run held allow_commands="
          f"{why['capabilities'].get('allow_commands')} — the pack still "
          "won, because a pack may deny what a capability grants")

    verify_chain(mgr.sysj.records)
    print("chains OK: system journal verified")
    print("GOVERNANCE DEMO: PASS")


if __name__ == "__main__":
    main()
