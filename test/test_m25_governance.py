"""M25: the governance pack — policy as declarative, self-tested,
explainable artifacts."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

CURL_INTENT = {"kind": "run_command", "argv": ["curl", "https://x.example"]}
ECHO_INTENT = {"kind": "run_command", "argv": ["echo", "hi"]}
WRITE_INTENT = {"kind": "write_file", "path": "out.txt", "content": "x"}

STRICT_PACK = {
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
        {"intent": CURL_INTENT, "expect": "deny"},
        {"intent": WRITE_INTENT, "expect": "default"},
        {"intent": {"kind": "write_file", "path": "etc/passwd",
                    "content": "x"}, "expect": "ask"},
    ],
}


def read_journal(runs_dir, run_id):
    jp = os.path.join(runs_dir, run_id, "journal.jsonl")
    if not os.path.isfile(jp):
        return []
    with open(jp) as f:
        return [json.loads(line) for line in f if line.strip()]


class TestEvaluatePolicy(unittest.TestCase):
    """M25-0: first-match evaluation with predicates."""

    def test_first_match_wins(self):
        from policy import evaluate_policy
        rules = [{"match": {"kind": "run_command"}, "decision": "deny"},
                 {"match": {"kind": "run_command"}, "decision": "ask"}]
        verdict = evaluate_policy(rules, ECHO_INTENT)
        self.assertEqual(verdict["matched"], 0)
        self.assertEqual(verdict["decision"], "deny")

    def test_predicates_narrow(self):
        from policy import evaluate_policy
        rules = STRICT_PACK["rules"]
        self.assertEqual(evaluate_policy(rules, CURL_INTENT)["decision"],
                         "deny")
        self.assertEqual(evaluate_policy(rules, ECHO_INTENT)["matched"],
                         None)
        self.assertEqual(evaluate_policy(
            rules, {"kind": "write_file", "path": "etc/hosts",
                    "content": "x"})["decision"], "ask")

    def test_unknown_op_rejected(self):
        from policy import evaluate_policy
        with self.assertRaises(ValueError):
            evaluate_policy([{"match": {"kind": "x", "where": [
                {"field": "f", "op": "regex", "value": "."}]},
                "decision": "deny"}], {"kind": "x"})


class TestPackPublication(unittest.TestCase):
    """M25-2: a pack proves itself at birth — failing vectors refuse
    publication."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.registry = RunManager(self.runs).registry

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_pack_publishes(self):
        art = self.registry.register("policy", "strict", STRICT_PACK,
                                     "prep")
        self.assertIsNotNone(art["artifact_id"])
        self.assertEqual(self.registry.by_name("strict")["content"],
                         STRICT_PACK)

    def test_failing_vectors_refuse_publication(self):
        import copy
        broken = copy.deepcopy(STRICT_PACK)
        broken["vectors"][0]["expect"] = "admit"  # a lie
        with self.assertRaises(ValueError) as ctx:
            self.registry.register("policy", "liar", broken, "prep")
        self.assertIn("vector 0 failed", str(ctx.exception))
        self.assertIsNone(self.registry.by_name("liar"))

    def test_no_vectors_refuse_publication(self):
        with self.assertRaises(ValueError) as ctx:
            self.registry.register("policy", "unproven",
                                   {"rules": STRICT_PACK["rules"]}, "prep")
        self.assertIn("unproven", str(ctx.exception))


class TestMonitorWiring(unittest.TestCase):
    """M25-1: pack denies/asks win; admits fall through; unknown packs
    are ignored on the record."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)
        self.mgr.registry.register("policy", "strict", STRICT_PACK, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, run_id, caps, steps):
        self.mgr.submit(RunSpec(goal="governed", run_id=run_id,
                                capabilities=caps, steps=steps,
                                clock=LogicalClock(BASE_MS)))
        return self.mgr.run_all()

    def test_pack_deny_wins(self):
        self._run("g1", {"policy_pack": "strict", "allow_commands": ["curl"]},
                  [{"kind": "intent", "intent": CURL_INTENT},
                   {"kind": "final", "answer": "done"}])
        denial = next(r for r in read_journal(self.runs, "g1")
                      if r["type"] == "intent.denied")
        self.assertIn("policy 'strict' rule 0", denial["payload"]["reason"])
        self.assertFalse(any(r["type"] == "effect.executed"
                             for r in read_journal(self.runs, "g1")))

    def test_pack_admit_falls_through_to_defaults(self):
        # the pack would allow curl; the capabilities do not — the
        # default branch still denies (defense in depth)
        self._run("g2", {"policy_pack": "strict", "allow_commands": []},
                  [{"kind": "intent", "intent": ECHO_INTENT},
                   {"kind": "final", "answer": "done"}])
        denial = next(r for r in read_journal(self.runs, "g2")
                      if r["type"] == "intent.denied")
        self.assertNotIn("policy", denial["payload"]["reason"])
        self.assertIn("not in allow_commands",
                      denial["payload"]["reason"])

    def test_unknown_pack_refused_on_the_record(self):
        # a run that names a policy is not run without it: the submission
        # is refused and the refusal is journaled (it used to run under
        # defaults with only a note in its capabilities)
        with self.assertRaises(ValueError) as ctx:
            self._run("g3", {"policy_pack": "ghost", "allow_commands": []},
                      [{"kind": "intent", "intent": ECHO_INTENT},
                       {"kind": "final", "answer": "done"}])
        self.assertIn("ghost", str(ctx.exception))
        refused = [r for r in self.mgr.sysj.records
                   if r["type"] == "api.rejected"]
        self.assertEqual(len(refused), 1)
        self.assertIn("unknown or not a policy",
                      refused[0]["payload"]["reason"])
        self.assertFalse(os.path.isfile(os.path.join(
            self.runs, "g3", "journal.jsonl")))

    def test_policy_internals_stay_out_of_the_journal(self):
        self._run("g4", {"policy_pack": "strict", "allow_commands": []},
                  [{"kind": "final", "answer": "done"}])
        journal_text = open(os.path.join(
            self.runs, "g4", "journal.jsonl")).read()
        self.assertNotIn("_policy_rules", journal_text)


class TestExplainDecision(unittest.TestCase):
    """M25-3: WHY, reconstructed from the journal."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)
        self.mgr.registry.register("policy", "strict", STRICT_PACK, "prep")
        self.mgr.submit(RunSpec(goal="governed", run_id="gx",
                                capabilities={"policy_pack": "strict",
                                              "allow_commands": ["curl"]},
                                steps=[{"kind": "intent",
                                        "intent": CURL_INTENT},
                                       {"kind": "final",
                                        "answer": "done"}],
                                clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        self.records = read_journal(self.runs, "gx")

    def tearDown(self):
        self.tmp.cleanup()

    def test_explains_a_policy_denial(self):
        from policy import explain_decision
        why = explain_decision(self.records, "gx", "intent-1",
                               registry=self.mgr.registry)
        self.assertIsNotNone(why)
        self.assertEqual(why["decision"], "deny")
        self.assertEqual(why["intent"], CURL_INTENT)
        self.assertEqual(why["source"]["type"], "policy-rule")
        self.assertEqual(why["source"]["pack"], "strict")
        self.assertEqual(why["source"]["rule_index"], 0)
        self.assertEqual(why["source"]["rule"]["decision"], "deny")
        self.assertIn("curl", json.dumps(why["source"]["rule"]))

    def test_explains_a_default_denial(self):
        from policy import explain_decision
        why = explain_decision(
            [{"type": "run.started", "payload": {
                "run_id": "r", "capabilities": {"allow_commands": []}}},
             {"type": "intent.proposed", "payload": {
                 "run_id": "r", "intent_id": "i1", "intent": ECHO_INTENT}},
             {"type": "intent.denied", "payload": {
                 "run_id": "r", "intent_id": "i1",
                 "reason": "program 'echo' not in allow_commands"}}],
            "r", "i1")
        self.assertEqual(why["source"]["type"], "monitor-default")
        self.assertIsNone(why["source"].get("pack"))

    def test_explains_nothing_for_unknown_intents(self):
        from policy import explain_decision
        self.assertIsNone(explain_decision(self.records, "gx", "nope"))


class TestPackLifecycle(unittest.TestCase):
    """M25-4: diffing and the checksum-verified travel bridge."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs_a = os.path.join(self.tmp.name, "a")
        self.runs_b = os.path.join(self.tmp.name, "b")
        self.reg_a = RunManager(self.runs_a).registry
        self.reg_b = RunManager(self.runs_b).registry
        self.reg_a.register("policy", "strict", STRICT_PACK, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def test_diff_shows_rule_changes(self):
        from policy import diff_packs
        import copy
        v2 = copy.deepcopy(STRICT_PACK)
        v2["rules"].append({"match": {"kind": "fetch_url"},
                            "decision": "ask", "reason": "no fetches"})
        diff = diff_packs(STRICT_PACK, v2)
        self.assertEqual(len(diff["added"]), 1)
        self.assertEqual(diff["added"][0]["decision"], "ask")
        self.assertEqual(diff["removed"], [])
        reverse = diff_packs(v2, STRICT_PACK)
        self.assertEqual(len(reverse["removed"]), 1)

    def test_export_install_bridge(self):
        from policy import export_policy, install_policy
        package = export_policy(self.reg_a, "strict")
        result = install_policy(self.reg_b, package, "bridge")
        self.assertFalse(result.get("deduped"))
        self.assertEqual(self.reg_b.by_name("strict")["content"],
                         STRICT_PACK)

    def test_install_refuses_tampered_checksum(self):
        from policy import export_policy, install_policy
        package = export_policy(self.reg_a, "strict")
        package["policy"]["rules"][0]["reason"] = "tampered"
        with self.assertRaises(ValueError) as ctx:
            install_policy(self.reg_b, package, "bridge")
        self.assertIn("checksum", str(ctx.exception))

    def test_install_refuses_failing_vectors(self):
        from policy import export_policy, install_policy
        import copy
        broken = copy.deepcopy(STRICT_PACK)
        broken["vectors"][0]["expect"] = "admit"
        import hashlib
        from protocol import canonicalize
        package = {"policy_name": "broken", "version": "1.0",
                   "checksum": "sha256:" + hashlib.sha256(
                       canonicalize(broken)).hexdigest(),
                   "policy": broken}
        with self.assertRaises(ValueError) as ctx:
            install_policy(self.reg_b, package, "bridge")
        self.assertIn("vector 0 failed", str(ctx.exception))
        self.assertIsNone(self.reg_b.by_name("broken"))


if __name__ == "__main__":
    unittest.main()
