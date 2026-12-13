"""M20-1: the grand integration test — every subsystem from M0 through
M19 asserted in sequence, in one scenario, on the combined journal."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock, verify_chain  # noqa: E402
from scheduler import RunManager, RunSpec, agent_reputation  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


class TestGrandIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.mgr = RunManager(self.runs, max_workers=1)
        self.registry = self.mgr.registry
        rows = {"rows": [{"x": [i / 100.0], "y": 2 * (i / 100.0) + 1}
                         for i in range(100)]}
        self.registry.register("dataset", "ds-grand", rows, "prep")
        self.registry.register("eval_suite", "suite-grand",
                               {"checks": [{"dataset_name": "ds-grand",
                                            "max_error": 0.25}]}, "prep")

    def tearDown(self):
        self.tmp.cleanup()

    def _journal(self, run_id):
        run_dir = os.path.join(self.runs, run_id)
        if not os.path.isdir(run_dir):
            return []
        recs = []
        names = sorted(n for n in os.listdir(run_dir)
                       if n.startswith("journal.jsonl")
                       and n.endswith(".jsonl"))
        # archives hold the compacted front of the journal; the active
        # file holds the live tail — archives must come first for the
        # hash chain to link
        names.sort(key=lambda n: (n == "journal.jsonl", n))
        for name in names:
            with open(os.path.join(run_dir, name)) as f:
                recs.extend(json.loads(line) for line in f if line.strip())
        return recs

    def _submit_and_run(self, run_id, goal, capabilities, steps):
        self.mgr.submit(RunSpec(goal=goal, run_id=run_id,
                                capabilities=capabilities, steps=steps,
                                clock=LogicalClock(BASE_MS)))
        return self.mgr.run_all()

    def test_every_subsystem_in_one_scenario(self):
        # -- monitor: traversal denied on the record --------------------
        self._submit_and_run(
            "escaper", "escape attempt", {"allow_commands": []},
            [{"kind": "intent", "intent": {
                "kind": "write_file", "path": "../../etc/escape",
                "content": "x"}},
             {"kind": "final", "answer": "tried"}])
        denial = next(r for r in self._journal("escaper")
                      if r["type"] == "intent.denied")
        self.assertIn("traversal", denial["payload"]["reason"])

        # -- memory: recall is a gated, journaled syscall ----------------
        self._submit_and_run(
            "rememberer", "remember this", {"allow_memory": True},
            [{"kind": "intent", "intent": {
                "kind": "memory.recall", "query": "grand"}},
             {"kind": "final", "answer": "recalled"}])
        self.assertTrue(any(
            r["type"] == "intent.proposed"
            and r["payload"]["intent"]["kind"] == "memory.recall"
            for r in self._journal("rememberer")))

        # -- turn cache: second identical turn is a 0-token hit ----------
        twin = [{"kind": "final", "answer": "twin answer"}]
        for rid in ("cache-a", "cache-b"):
            self._submit_and_run(
                rid, "cacheable question", {"cache_policy": "on"}, twin)
        b_turns = [r for r in self._journal("cache-b")
                   if r["type"] == "model.turn"]
        self.assertTrue(b_turns[0]["payload"].get("cached") is True)
        self.assertEqual(b_turns[0]["payload"]["usage"]["input_tokens"], 0)

        # -- tiering: model_policy routes to the routine tier ------------
        self.registry.register("model_policy", "policy-grand",
                               {"rule": {"max_context_tokens": 100000}},
                               "prep")
        from model import CannedModel, TieredCannedModel
        tiered_model = TieredCannedModel(
            CannedModel([{"kind": "final", "answer": "routine answer"}],
                        "small"),
            CannedModel([{"kind": "final", "answer": "complex answer"}],
                        "big"))
        self.mgr.submit(RunSpec(goal="tiered work", run_id="tiered",
                                capabilities={"model_policy": "policy-grand"},
                                model=tiered_model,
                                clock=LogicalClock(BASE_MS)))
        self.mgr.run_all()
        turn = next(r for r in self._journal("tiered")
                    if r["type"] == "model.turn")
        self.assertEqual(turn["payload"].get("tier"), "routine")

        # -- model lifecycle: born quarantined, eval flips the gate ------
        self._submit_and_run(
            "trainer", "train the model",
            {"allow_train": True, "allow_datasets": ["ds-grand"],
             "max_train_params": 10},
            [{"kind": "intent", "intent": {
                "kind": "train.start",
                "spec": {"input_dim": 1,
                         "layers": [{"kind": "linear", "units": 1}],
                         "seed": 7},
                "dataset_name": "ds-grand", "model_name": "grand-model",
                "epochs": 100, "lr": 0.2, "checkpoint_every": 50,
                "suite_name": "suite-grand"}},
             {"kind": "final", "answer": "training done"}])
        child = self._journal("trainer.train-intent-1")
        self.assertTrue(any(r["type"] == "train.checkpoint" for r in child))
        self.assertTrue(any(r["type"] == "train.finished" for r in child))
        self.assertEqual(self.registry.gate_status("grand-model"),
                         "quarantined")
        self._submit_and_run(
            "evaluator", "evaluate the model", {"allow_eval": True},
            [{"kind": "intent", "intent": {
                "kind": "eval.run", "model_name": "grand-model",
                "suite_name": "suite-grand"}},
             {"kind": "final", "answer": "evaluated"}])
        self.assertEqual(self.registry.gate_status("grand-model"),
                         "verified")
        gate_fact = self.registry.by_name(
            "fact:model-gate:grand-model:suite-grand")
        self.assertIsNotNone(gate_fact)
        self.assertIs(gate_fact["content"]["passed"], True)

        # -- skills: inline expansion through the same pipeline ----------
        self.registry.register("skill", "grand-skill", {
            "steps": [{"kind": "intent", "intent": {
                "kind": "write_file", "path": "skill-out.txt",
                "content": "from the skill"}}],
            "required_capabilities": {"allow_commands": []},
            "params": []}, "prep")
        self._submit_and_run(
            "skill-user", "use the skill",
            {"allow_skills": ["grand-skill"], "allow_commands": []},
            [{"kind": "intent", "intent": {
                "kind": "skill.run", "skill_name": "grand-skill",
                "params": {}}},
             {"kind": "final", "answer": "skill ran"}])
        self.assertTrue(any(
            r["type"] == "effect.executed"
            and r["payload"]["receipt"].get("path") == "skill-out.txt"
            for r in self._journal("skill-user")))

        # -- packages: checksum-verified install --------------------------
        import hashlib
        from protocol import canonicalize
        skill_content = self.registry.by_name("grand-skill")["content"]
        checksum = "sha256:" + hashlib.sha256(
            canonicalize(skill_content)).hexdigest()
        self.registry.install_package(
            {"skill_name": "grand-packaged", "version": "1.0",
             "checksum": checksum, "skill": skill_content},
            installer_run_id="op")
        self.assertIsNotNone(self.registry.by_name("grand-packaged"))

        # -- social: negotiation, message, reputation ---------------------
        self._submit_and_run(
            "grand-proposer", "negotiate",
            {"allow_negotiate": True, "allow_messages": True},
            [{"kind": "intent", "intent": {
                "kind": "agent.negotiate", "target_agent": "grand-worker",
                "task_description": "contribute"}},
             {"kind": "intent", "intent": {
                 "kind": "agent.message", "target_agent": "grand-worker",
                 "message": "hello"}},
             {"kind": "final", "answer": "socialized"}])
        recs = self._journal("grand-proposer")
        self.assertTrue(any(r["type"] == "negotiation.accepted"
                            for r in recs))
        self.assertTrue(any(r["type"] == "agent.message" for r in recs))
        rep = agent_reputation(self.mgr.sysj.records)
        self.assertIn("grand-proposer", rep)

        # -- spawn: child run with narrowed grants ------------------------
        self._submit_and_run(
            "spawner", "spawn a helper", {"allow_spawn": True},
            [{"kind": "intent", "intent": {
                "kind": "spawn_run", "child_goal": "write the helper file",
                "child_steps": [
                    {"kind": "intent", "intent": {
                        "kind": "write_file", "path": "helper.txt",
                        "content": "hi"}},
                    {"kind": "final", "answer": "helper written"}],
                "child_capabilities": {"allow_commands": []}}},
             {"kind": "final", "answer": "spawned"}])
        self.assertTrue(any(r["type"] == "run.finished"
                            for r in self._journal("spawner.child-intent-1")))

        # -- fork: branch from a prior sequence point ---------------------
        from_seq = next(r["seq"] for r in self._journal("cache-a")
                        if r["type"] == "run.started")
        self._submit_and_run(
            "forker", "fork it", {"allow_fork": True},
            [{"kind": "intent", "intent": {
                "kind": "run.fork", "source_run_id": "cache-a",
                "from_seq": from_seq}},
             {"kind": "final", "answer": "forked"}])
        fork_effect = next(r for r in self._journal("forker")
                           if r["type"] == "effect.executed"
                           and r["payload"]["receipt"].get("kind") == "fork")
        child_run_id = fork_effect["payload"]["receipt"]["child_run_id"]
        self.assertTrue(self._journal(child_run_id))

        # -- plugins: custom intent kind without touching the kernel ------
        from plugins import PluginManager
        pdir = os.path.join(self.runs, "plugins")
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
        plugin_mgr = PluginManager(pdir, trust_plugins=True)
        loaded = plugin_mgr.load_all()
        api = plugin_mgr.api
        self.assertEqual(loaded, ["reverse"])
        self.assertIn("reverse_text", api.intent_kinds)
        receipt = api.effector_handlers["reverse_text"](
            {"kind": "reverse_text", "text": "grand"}, "p-1", run_id="plugin")
        self.assertEqual(receipt["text"], "dnarg")

        # -- federation: gossip out, import in ----------------------------
        from federation import Federation
        fed_dir = os.path.join(self.runs, "federation")
        fed_a = Federation(os.path.join(self.runs, "instance-a"),
                           os.path.join(fed_dir, "gossip"), "instance-a")
        fed_b = Federation(os.path.join(self.runs, "instance-b"),
                           os.path.join(fed_dir, "gossip"), "instance-b")
        fed_a.publish_fact({"claim_id": "claim:grand-model-gate",
                            "statement": "grand-model passed its gate",
                            "confidence": 0.99})
        fed_a.publish_skill("peer-skill", {
            "steps": [{"kind": "final", "answer": "from a peer"}],
            "required_capabilities": {"allow_commands": []}, "params": []})
        imported = fed_b.import_facts(self.registry) + \
            fed_b.import_skills(self.registry)
        self.assertGreaterEqual(imported, 2)

        # -- maintenance: the self-sustaining cycle ------------------------
        from auto import maintenance_cycle
        summary = maintenance_cycle(
            self.runs, self.registry,
            backup_dest=os.path.join(self.runs, "backups"),
            compact_threshold=1024)
        self.assertTrue(summary.get("backup"))

        # -- observability: doctor, metrics, profiler ----------------------
        from doctor import run_doctor
        from metrics import export_metrics
        from profiler import profile_journal
        self.assertIsInstance(run_doctor(self.runs), list)
        self.assertIn("harnessos_", export_metrics(self.runs))
        self.assertTrue(profile_journal(self._journal("trainer")))

        # -- the combined journal verifies (per file; archives are
        #    independent chains bridged by the snapshot record) -----------
        for name in sorted(os.listdir(self.runs)):
            run_dir = os.path.join(self.runs, name)
            if not os.path.isdir(run_dir):
                continue
            for n in os.listdir(run_dir):
                if n.startswith("journal.jsonl") and n.endswith(".jsonl"):
                    with open(os.path.join(run_dir, n)) as f:
                        verify_chain([json.loads(line) for line in f
                                      if line.strip()])
        verify_chain(self.mgr.sysj.records)

        # -- coverage: the scenario touched every subsystem ----------------
        all_types = set()
        for name in sorted(os.listdir(self.runs)):
            jp = os.path.join(self.runs, name, "journal.jsonl")
            if os.path.isfile(jp):
                all_types.update(r["type"] for r in self._journal(name))
        for expected in ("intent.denied", "intent.admitted", "model.turn",
                         "train.checkpoint", "train.finished",
                         "negotiation.accepted", "agent.message",
                         "effect.executed", "run.finished"):
            self.assertIn(expected, all_types)


if __name__ == "__main__":
    unittest.main()
