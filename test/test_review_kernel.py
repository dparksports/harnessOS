"""Regression tests for the review fixes: one test per fixed defect.

Each test names the defect it pins. Unless a docstring says otherwise, the
test fails on the code before the fix.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from agent import Agent                                     # noqa: E402
from attenuate import narrow_capabilities                   # noqa: E402
from context import build_context                           # noqa: E402
from devices import REFERENCE_CATALOG, SimBus               # noqa: E402
from egress import compile_acl                              # noqa: E402
from effector import Effector                               # noqa: E402
from ledger import (ChainError, Ledger, LogicalClock,       # noqa: E402
                    compact_journal, journal_at_rest, read_history,
                    verify_chain)
from model import CannedModel, OpenAICompatModel            # noqa: E402
from monitor import decide                                  # noqa: E402
from protocol import (                                      # noqa: E402
    EFFECT_COMMIT, EFFECT_EXECUTED, EFFECT_SUPERSEDED, INTENT_ADMITTED,
    INTENT_DENIED, INTENT_PROPOSED, MODEL_TURN, QUOTA_EXCEEDED,
    RUN_FINISHED, RUN_PARKED, RUN_STARTED, claim_id, redact, valid_run_id,
    validate_intent)
from registry import Registry                               # noqa: E402
from replay import fold                                     # noqa: E402
from scheduler import RunManager, RunSpec                   # noqa: E402
import effector as effector_module                          # noqa: E402
import auto                                                 # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)


def clock():
    return LogicalClock(BASE_MS)


def load(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def typed(records, rtype):
    return [r for r in records if r["type"] == rtype]


def truncate_to(path, count):
    """Simulate a crash after `count` records. A prefix of a hash chain is
    itself a valid chain, so the journal still opens."""
    with open(path) as f:
        lines = f.readlines()
    with open(path, "w") as f:
        f.writelines(lines[:count])


def final(answer="done"):
    return {"kind": "final", "answer": answer}


def echo_step(word="hi"):
    return {"kind": "intent", "intent": {"kind": "run_command",
                                         "argv": ["echo", word]}}


def write_step(path, content="x"):
    return {"kind": "intent", "intent": {"kind": "write_file",
                                         "path": path, "content": content}}


def submit(mgr, run_id, goal, caps, steps):
    mgr.submit(RunSpec(goal=goal, run_id=run_id, capabilities=caps,
                       steps=steps, clock=clock()))
    return mgr.run_all()


def journal_of(runs, run_id):
    return load(os.path.join(runs, run_id, "journal.jsonl"))


def direct_agent(root, run_id, caps, steps, **kw):
    return Agent(os.path.join(root, run_id, "journal.jsonl"), run_id,
                 "goal", caps, CannedModel(steps),
                 os.path.join(root, run_id, "workspace"), clock=clock(),
                 **kw)


class _Server:
    """A local HTTP fixture on an ephemeral port. `routes` maps a path to
    body bytes, or to ("redirect", location). Every hit is recorded."""

    def __init__(self, routes):
        self.routes = routes
        self.hits = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                outer.hits.append(self.path)
                target = outer.routes.get(self.path)
                if isinstance(target, tuple) and target[0] == "redirect":
                    self.send_response(302)
                    self.send_header("Location", target[1])
                    self.end_headers()
                    return
                if target is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                body = target if isinstance(target, bytes) \
                    else target.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever,
                         daemon=True).start()

    @property
    def port(self):
        return self.httpd.server_address[1]

    @property
    def host(self):
        return f"127.0.0.1:{self.port}"

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.port}"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Scratch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.runs = os.path.join(self.root, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def server(self, routes):
        srv = _Server(routes)
        self.addCleanup(srv.close)
        return srv


# --- capability narrowing -------------------------------------------------

class TestCapabilityNarrowing(Scratch):
    """One narrowing rule at every delegation boundary (P1)."""

    GRANTOR = {"allow_commands": ["echo", "ls"], "allow_fork": True,
               "max_train_params": 10, "trust": {"web": "verify"}}

    def test_each_type_narrows_by_its_rule(self):
        ok = {"allow_commands": ["echo"], "allow_fork": False,
              "max_train_params": 3, "trust": {"web": "verify"}}
        self.assertEqual(narrow_capabilities(self.GRANTOR, ok), (ok, ""))

    def test_each_type_cannot_grow(self):
        for bad in ({"allow_commands": ["curl"]},
                    {"allow_update": True},
                    {"max_train_params": 11},
                    {"trust": {"web": "trusted"}},
                    {"allow_spawn": True},
                    {"_usage": {"effects": 0}},
                    {"not_held": True},
                    {"not_held": {"a": 1}},
                    {"not_held": 5}):
            narrowed, reason = narrow_capabilities(self.GRANTOR, bad)
            self.assertEqual(narrowed, {}, bad)
            self.assertTrue(reason.startswith("capability escalation "
                                              "denied"), (bad, reason))

    def test_nothing_may_be_delegated_by_any_grantor(self):
        """An empty list, a False, a zero or a None grants nothing, so it
        narrows even a grantor that does not hold the key."""
        for key, value in (("allow_commands", []), ("allow_fork", False),
                           ("max_train_params", 0), ("never_held", []),
                           ("never_held", False), ("never_held", None)):
            self.assertEqual(
                narrow_capabilities({"allow_spawn": True}, {key: value}),
                ({key: value}, ""), (key, value))

    def test_spawn_child_cannot_raise_a_numeric_ceiling(self):
        decision = decide({"kind": "spawn_run", "child_goal": "g",
                           "child_capabilities": {
                               "max_train_params": 1000}},
                          {"allow_spawn": True, "max_train_params": 10})
        self.assertEqual(decision["decision"], "deny")
        self.assertTrue(decision["reason"].startswith(
            "capability escalation denied"))

    def test_spawn_child_cannot_inherit_a_changed_object(self):
        decision = decide({"kind": "spawn_run", "child_goal": "g",
                           "child_capabilities": {
                               "trust": {"web": "trusted"}}},
                          {"allow_spawn": True,
                           "trust": {"web": "verify"}})
        self.assertEqual(decision["decision"], "deny")

    def test_spawn_child_empty_grant_is_not_escalation(self):
        """Passes before the fix as well: this guards the narrowing rule
        against over-restricting (an empty allow-list is not escalation,
        whichever side holds the key)."""
        decision = decide({"kind": "spawn_run", "child_goal": "g",
                           "child_capabilities": {"allow_commands": []}},
                          {"allow_spawn": True})
        self.assertEqual(decision["decision"], "admit")

    def test_workflow_cannot_exceed_what_the_caller_holds(self):
        mgr = RunManager(self.runs)
        mgr.registry.register("workflow", "trainer", {
            "name": "trainer", "version": "1.0", "inputs": [],
            "steps": [{"name": "go", "kind": "intents", "intents": [
                {"kind": "write_file", "path": "o.txt", "content": "x"}]}],
            "capabilities_required": {"max_train_params": 10},
            "outputs": ["o.txt"],
            "outputs": []}, "test")
        with self.assertRaises(ValueError) as ctx:
            mgr.run_workflow("trainer", {}, parent_run_id="op",
                             caller_capabilities={"max_train_params": 2})
        self.assertIn("exceeds what the caller holds", str(ctx.exception))

    def test_workflow_cannot_grant_itself_spawn_rights(self):
        mgr = RunManager(self.runs)
        mgr.registry.register("workflow", "spawner", {
            "name": "spawner", "version": "1.0", "inputs": [],
            "steps": [{"name": "go", "kind": "intents", "intents": [
                {"kind": "write_file", "path": "o.txt", "content": "x"}]}],
            "capabilities_required": {"allow_spawn": True},
            "outputs": ["o.txt"],
            "outputs": []}, "test")
        with self.assertRaises(ValueError):
            mgr.run_workflow("spawner", {}, parent_run_id="op",
                             caller_capabilities={"allow_spawn": True})


# --- the effector is total; every admission ends in an effect record ------

class ExplodingBus(SimBus):
    def __init__(self, state_path):
        super().__init__(state_path, REFERENCE_CATALOG)
        self.calls = 0

    def command(self, name, command, args):
        self.calls += 1
        raise RuntimeError("bus fault after the command was sent")


class CountingBus(SimBus):
    def __init__(self, state_path):
        super().__init__(state_path, REFERENCE_CATALOG)
        self.fires = []

    def command(self, name, command, args):
        receipt = super().command(name, command, args)
        if not receipt.get("error"):
            self.fires.append((name, command))
        return receipt


class TestTotalExecutionAndFencing(Scratch):
    def test_execute_returns_a_receipt_when_the_effect_raises(self):
        effector = Effector(os.path.join(self.root, "ws"))
        with mock.patch.object(Effector, "_write_file",
                               side_effect=RuntimeError("disk on fire")):
            receipt = effector.execute({"kind": "write_file",
                                        "path": "a.txt", "content": "a"},
                                       "intent-1", run_id="r")
        self.assertTrue(receipt["raised"])
        self.assertIn("disk on fire", receipt["error"])

    def test_a_fenced_effect_that_raised_is_superseded_never_retried(self):
        """The command was sent to the bus and THEN the loop died: the
        outcome is unknown. The loop used to crash out of run(); a retry
        would fire the actuator a second time."""
        bus = ExplodingBus(os.path.join(self.root, "bus.json"))
        caps = {"allow_devices": ["valve-1"], "_devices": REFERENCE_CATALOG}
        steps = [{"kind": "intent", "intent": {
            "kind": "device.command", "device": "valve-1",
            "command": "set", "args": {"position": 10}}}, final()]
        first = direct_agent(self.root, "r", caps, steps, device_bus=bus)
        outcome = first.run()
        self.assertEqual(outcome["payload"]["answer"], "done")
        recs = journal_of(self.root, "r")
        self.assertEqual(len(typed(recs, EFFECT_COMMIT)), 1)
        self.assertEqual(len(typed(recs, EFFECT_SUPERSEDED)), 1)
        self.assertEqual(
            [r for r in typed(recs, EFFECT_EXECUTED)
             if r["payload"].get("intent_id") == "intent-1"], [])
        verify_chain(recs)
        # resuming the run re-proposes nothing: one call to the bus, ever
        direct_agent(self.root, "r", caps, [final("again")],
                     device_bus=bus).run()
        self.assertEqual(bus.calls, 1)
        recs = journal_of(self.root, "r")
        self.assertEqual(len(typed(recs, EFFECT_COMMIT)), 1)
        self.assertEqual(len(typed(recs, EFFECT_SUPERSEDED)), 1)

    def _dangling(self, intent, extra=()):
        """A journal that stops right after an admission (crash)."""
        run_id = "dangly"
        led = Ledger(os.path.join(self.runs, run_id, "journal.jsonl"),
                     clock=clock()).open()
        led.append(RUN_STARTED, {"run_id": run_id, "goal": "g",
                                 "capabilities": {}})
        led.append(MODEL_TURN, {"run_id": run_id, "index": 0,
                                "response": {"kind": "intent",
                                             "intent": intent},
                                "usage": {"input_tokens": 1,
                                          "output_tokens": 1}})
        led.append(INTENT_PROPOSED, {"run_id": run_id, "intent_id": "i-1",
                                     "intent": intent})
        led.append(INTENT_ADMITTED, {"run_id": run_id, "intent_id": "i-1",
                                     "capability": "test", "reason": "setup"})
        for rtype, payload in extra:
            led.append(rtype, payload)
        led.close()
        return run_id

    def test_dangling_run_wait_reparks_on_resume(self):
        """run.wait is not an effect. A crash between its admission and
        run.parked used to hand it to the effector, which answered with an
        error receipt — the run then ran on and was never parked."""
        run_id = self._dangling({"kind": "run.wait", "event": "deploy"})
        result = direct_agent(self.runs, run_id, {}, [final("after")]).run()
        self.assertTrue(result.get("parked"))
        self.assertEqual(result.get("event"), "deploy")
        recs = journal_of(self.runs, run_id)
        self.assertEqual(len(typed(recs, RUN_PARKED)), 1)
        self.assertEqual(typed(recs, EFFECT_EXECUTED), [])
        self.assertEqual(typed(recs, RUN_FINISHED), [])

    def test_human_approved_run_wait_parks(self):
        """ask_on escalates denials; run.wait is admitted by default, so a
        policy pack is what routes it to the human."""
        mgr = RunManager(self.runs, max_workers=1)
        mgr.registry.register("policy", "ask-wait", {
            "rules": [{"match": {"kind": "run.wait"}, "decision": "ask",
                       "reason": "waits need a human"}],
            "vectors": [{"intent": {"kind": "run.wait", "event": "e"},
                         "expect": "ask"}]}, "test")
        caps = {"policy_pack": "ask-wait"}
        steps = [{"kind": "intent", "intent": {"kind": "run.wait",
                                               "event": "deploy"}},
                 final("never reached")]
        self.assertEqual(submit(mgr, "waiter", "wait for deploy", caps,
                                steps)["waiter"], "waiting")
        self.approve(mgr, "waiter", "intent-1")
        outcomes = submit(mgr, "waiter", "wait for deploy", caps, steps)
        self.assertEqual(outcomes["waiter"], "parked")
        recs = journal_of(self.runs, "waiter")
        self.assertEqual(len(typed(recs, RUN_PARKED)), 1)
        self.assertEqual(typed(recs, EFFECT_EXECUTED), [])
        self.assertEqual(mgr.parked_runs(), {"waiter": "deploy"})

    def test_human_approved_skill_runs_its_steps(self):
        mgr = RunManager(self.runs, max_workers=1)
        mgr.registry.register("skill", "w", TWO_WRITES, "trainer")
        mgr.registry.register("policy", "ask-skill", {
            "rules": [{"match": {"kind": "skill.run"}, "decision": "ask",
                       "reason": "skills need a human"}],
            "vectors": [{"intent": {"kind": "skill.run",
                                    "skill_name": "w", "params": {}},
                         "expect": "ask"}]}, "test")
        caps = {"policy_pack": "ask-skill", "allow_skills": ["w"]}
        steps = [skill_run("w"), final()]
        self.assertEqual(submit(mgr, "sk", "do the skill", caps,
                                steps)["sk"], "waiting")
        TestTotalExecutionAndFencing.approve(mgr, "sk", "intent-1")
        self.assertEqual(submit(mgr, "sk", "do the skill", caps,
                                steps)["sk"], "finished")
        workspace = os.path.join(self.runs, "sk", "workspace")
        self.assertTrue(os.path.isfile(os.path.join(workspace, "a.txt")))
        self.assertTrue(os.path.isfile(os.path.join(workspace, "b.txt")))

    @staticmethod
    def approve(mgr, run_id, intent_id, approved=True):
        path = os.path.join(mgr.runs_dir, "approvals",
                            f"{run_id}.{intent_id}.ask.json")
        with open(path) as f:
            ask = json.load(f)
        ask["decision"] = {"approved": approved, "by": "test"}
        with open(path, "w") as f:
            json.dump(ask, f)


# --- skills ----------------------------------------------------------------

TWO_WRITES = {"steps": [write_step("a.txt", "a"), write_step("b.txt", "b"),
                        {"kind": "final", "answer": "ok"}],
              "required_capabilities": {"allow_commands": [],
                                        "allow_read_paths": [],
                                        "allow_domains": []},
              "params": []}


def skill_run(name, params=None):
    return {"kind": "intent", "intent": {"kind": "skill.run",
                                         "skill_name": name,
                                         "params": params or {}}}


class TestSkills(Scratch):
    def manager(self, skills):
        mgr = RunManager(self.runs, max_workers=1)
        for name, content in skills.items():
            mgr.registry.register("skill", name, content, "trainer")
        return mgr

    def test_inner_ids_are_unique_per_invocation(self):
        """Step ids were `skill-<name>.<n>`: every invocation of a skill
        shared them, so a stale approval, an artifact or a claim verdict
        from one invocation attached to the next."""
        mgr = self.manager({"w": TWO_WRITES})
        caps = {"allow_skills": ["w"]}
        submit(mgr, "twice", "use the skill twice", caps,
               [skill_run("w"), skill_run("w"), final()])
        recs = journal_of(self.runs, "twice")
        inner = sorted({r["payload"]["intent_id"]
                        for r in typed(recs, INTENT_PROPOSED)
                        if r["payload"]["intent"]["kind"] == "write_file"})
        self.assertEqual(inner, ["intent-1.s1", "intent-1.s2",
                                 "intent-2.s1", "intent-2.s2"])
        self.assertEqual(
            len([r for r in typed(recs, EFFECT_EXECUTED)
                 if r["payload"]["receipt"].get("kind") == "write_file"]), 4)

    # record numbers in a complete two-step skill run:
    #   0 run.started, 1 model.turn, 2 proposed(intent-1),
    #   3 admitted(intent-1)            <- 4: crash after the outer admission
    #   4 proposed(.s1), 5 admitted(.s1)
    #   6 effect(.s1)                   <- 7: crash after step 1 executed
    #   7 proposed(.s2), 8 admitted(.s2), 9 effect(.s2), 10 effect(intent-1)
    #   11 model.turn, 12 run.finished
    AFTER_OUTER_ADMISSION, AFTER_STEP_ONE = 4, 7

    def _crashed_skill_run(self, records_kept):
        mgr = self.manager({"w": TWO_WRITES})
        caps = {"allow_skills": ["w"]}
        submit(mgr, "sk", "do the skill", caps, [skill_run("w"), final()])
        full = journal_of(self.runs, "sk")
        self.assertEqual(len(full), 13)
        truncate_to(os.path.join(self.runs, "sk", "journal.jsonl"),
                    records_kept)
        return mgr, caps

    def _writes(self, recs, inner_id):
        return len([r for r in typed(recs, EFFECT_EXECUTED)
                    if r["payload"].get("intent_id") == inner_id])

    def _assert_each_step_ran_exactly_once(self):
        outcomes = submit(self.mgr, "sk", "do the skill", self.caps,
                          [skill_run("w"), final()])
        self.assertEqual(outcomes["sk"], "finished")
        recs = journal_of(self.runs, "sk")
        self.assertEqual(self._writes(recs, "intent-1.s1"), 1)
        self.assertEqual(self._writes(recs, "intent-1.s2"), 1)
        skill_effects = [r for r in typed(recs, EFFECT_EXECUTED)
                         if r["payload"]["intent_id"] == "intent-1"
                         and not r["payload"]["receipt"].get("__waiting__")]
        self.assertEqual(len(skill_effects), 1)
        verify_chain(recs)

    def test_resume_after_step_one_executed_continues_at_step_two(self):
        """The skill left open by the crash continues at its first
        UNFINISHED step; the finished one is never run twice."""
        self.mgr, self.caps = self._crashed_skill_run(self.AFTER_STEP_ONE)
        self._assert_each_step_ran_exactly_once()

    def test_resume_between_step_one_admission_and_effect(self):
        self.mgr, self.caps = self._crashed_skill_run(self.AFTER_OUTER_ADMISSION
                                                     + 2)
        self._assert_each_step_ran_exactly_once()

    def test_resume_right_after_the_outer_admission_runs_every_step(self):
        self.mgr, self.caps = self._crashed_skill_run(
            self.AFTER_OUTER_ADMISSION)
        self._assert_each_step_ran_exactly_once()

    def test_parameter_cannot_restructure_its_step(self):
        """Templating used to string-replace inside serialized JSON: a
        parameter carrying a quote broke the document (or rewrote it)."""
        tricky = 'a", "content": "pwned'
        mgr = self.manager({"t": {
            "steps": [write_step("{{p}}", "x"), {"kind": "final",
                                                 "answer": "ok"}],
            "required_capabilities": {"allow_commands": [],
                                      "allow_read_paths": [],
                                      "allow_domains": []},
            "params": ["p"]}})
        outcomes = submit(mgr, "tricky", "render a parameter",
                          {"allow_skills": ["t"]},
                          [skill_run("t", {"p": tricky}), final()])
        self.assertEqual(outcomes["tricky"], "finished")
        recs = journal_of(self.runs, "tricky")
        proposed = [r["payload"]["intent"] for r in typed(recs, INTENT_PROPOSED)
                    if r["payload"]["intent_id"] == "intent-1.s1"]
        # the value landed in its field and nowhere else: the monitor then
        # refuses the quotes in a path component, on the record
        self.assertEqual(proposed, [{"kind": "write_file", "path": tricky,
                                     "content": "x"}])
        self.assertEqual(os.listdir(os.path.join(
            self.runs, "tricky", "workspace")), ["artifacts"])

    def test_rejected_inner_step_aborts_the_skill_at_that_step(self):
        mgr = self.manager({"w": {
            "steps": [echo_step("inside a skill"), write_step("b.txt", "b"),
                      {"kind": "final", "answer": "ok"}],
            "required_capabilities": {"allow_commands": [],
                                      "allow_read_paths": [],
                                      "allow_domains": []},
            "params": []}})
        caps = {"allow_skills": ["w"], "ask_on": {"intents": ["run_command"]}}
        steps = [skill_run("w"), final()]
        outcomes = submit(mgr, "rej", "do the skill", caps, steps)
        self.assertEqual(outcomes["rej"], "waiting")
        TestTotalExecutionAndFencing.approve(mgr, "rej", "intent-1.s1",
                                             approved=False)
        submit(mgr, "rej", "do the skill", caps, steps)
        recs = journal_of(self.runs, "rej")
        skill_receipt = next(
            r["payload"]["receipt"] for r in typed(recs, EFFECT_EXECUTED)
            if r["payload"]["intent_id"] == "intent-1"
            and not r["payload"]["receipt"].get("__waiting__"))
        self.assertIn("inner step 1 denied", skill_receipt["error"])
        self.assertEqual(
            [r for r in typed(recs, INTENT_PROPOSED)
             if r["payload"]["intent_id"] == "intent-1.s2"], [])
        self.assertFalse(os.path.exists(os.path.join(
            self.runs, "rej", "workspace", "b.txt")))


# --- approvals -------------------------------------------------------------

class TestApprovals(Scratch):
    def test_approval_is_bound_to_the_intent_it_answers(self):
        mgr = RunManager(self.runs, max_workers=1)
        caps = {"ask_on": {"intents": ["run_command"]}}
        steps = [echo_step("hello"), final()]
        self.assertEqual(submit(mgr, "ask", "write a file", caps,
                                steps)["ask"], "waiting")
        path = os.path.join(self.runs, "approvals", "ask.intent-1.ask.json")
        with open(path) as f:
            ask = json.load(f)
        self.assertTrue(ask.get("intent_sha256"))
        # a decision that answers a DIFFERENT intent under the same id
        tampered = dict(ask)
        tampered["intent"] = {"kind": "run_command",
                              "argv": ["echo", "something else"]}
        tampered["decision"] = {"approved": True, "by": "someone"}
        with open(path, "w") as f:
            json.dump(tampered, f)
        submit(mgr, "ask", "write a file", caps, steps)
        recs = journal_of(self.runs, "ask")
        denial = typed(recs, INTENT_DENIED)[-1]
        self.assertIn("does not match", denial["payload"]["reason"])
        workspace = os.path.join(self.runs, "ask", "workspace")
        self.assertEqual(os.listdir(workspace), ["artifacts"])
        self.assertEqual(typed(journal_of(self.runs, "ask"),
                               EFFECT_EXECUTED), [])

    def test_matching_decision_executes_and_legacy_files_still_count(self):
        mgr = RunManager(self.runs, max_workers=1)
        caps = {"ask_on": {"intents": ["run_command"]}}
        steps = [echo_step("hello"), final()]
        submit(mgr, "ok", "run a command", caps, steps)
        TestTotalExecutionAndFencing.approve(mgr, "ok", "intent-1")
        self.assertEqual(submit(mgr, "ok", "run a command", caps,
                                steps)["ok"], "finished")
        self.assertIn("hello", json.dumps(journal_of(self.runs, "ok")))
        # an ask file written before digests existed carries no binding
        submit(mgr, "old", "run another", caps, [echo_step("there"), final()])
        path = os.path.join(self.runs, "approvals", "old.intent-1.ask.json")
        with open(path) as f:
            ask = json.load(f)
        del ask["intent_sha256"]
        ask["decision"] = {"approved": True}
        with open(path, "w") as f:
            json.dump(ask, f)
        self.assertEqual(submit(mgr, "old", "run another", caps,
                                [echo_step("there"), final()])["old"],
                         "finished")

    def test_a_preapproved_unattended_run_executes_instead_of_crashing(self):
        """The monitor's pre-approved admit carried no `capability` key and
        the loop read `decision["capability"]`: an unattended run whose
        ask was pre-approved died with a KeyError."""
        caps = {"unattended": True, "ask_on": {"intents": ["run_command"]},
                "ask_preapproved": ["run_command"]}
        result = direct_agent(self.root, "pre", caps,
                              [echo_step("hello"), final()]).run()
        self.assertEqual(result["payload"]["answer"], "done")
        recs = journal_of(self.root, "pre")
        self.assertEqual(
            [r["payload"]["capability"] for r in typed(recs, INTENT_ADMITTED)],
            ["pre-approved"])
        self.assertEqual(len(typed(recs, EFFECT_EXECUTED)), 1)


# --- the believe pipe ------------------------------------------------------

MARKER = "TOPSECRET-OBSERVATION"


class TestClaimsAndHandles(Scratch):
    BIG_BODY = ("MARKER " * 400).replace("MARKER", MARKER).encode()

    def fetch_steps(self, *rest):
        fetch = {"kind": "intent", "intent": {"kind": "fetch_url",
                                              "url": self.url}}
        return [fetch, *rest, final()]

    def setUp(self):
        super().setUp()
        self.server = self.server({"/big": self.BIG_BODY, "/p": b"small"})
        self.url = f"{self.server.origin}/big"

    def test_quarantined_handle_read_is_withheld(self):
        """Handles lived in the run workspace, so `read_file` simply read
        the bytes the believe pipe was withholding from the context."""
        caps = {"allow_domains": [self.server.host]}
        direct_agent(self.root, "q", caps,
                     self.fetch_steps(
                         {"kind": "intent", "intent": {
                             "kind": "read_file",
                             "path": "artifacts/intent-1.fetch.txt"}})).run()
        recs = journal_of(self.root, "q")
        denials = typed(recs, INTENT_DENIED)
        self.assertEqual(len(denials), 1)
        self.assertIn("content withheld", denials[0]["payload"]["reason"])
        self.assertNotIn(MARKER, typed(recs, MODEL_TURN)[-1]["payload"][
            "context"])

    def test_handle_read_through_a_symlink_is_withheld(self):
        """The verdict follows the resolved path: a link planted in the
        workspace is the same read as naming the handle."""
        caps = {"allow_domains": [self.server.host]}
        agent = direct_agent(self.root, "sym", caps, self.fetch_steps(
            {"kind": "intent", "intent": {"kind": "read_file",
                                          "path": "link.txt"}}))
        # dangling until the fetch stores the handle
        os.symlink("artifacts/intent-1.fetch.txt",
                   os.path.join(self.root, "sym", "workspace", "link.txt"))
        agent.run()
        denials = typed(journal_of(self.root, "sym"), INTENT_DENIED)
        self.assertEqual(len(denials), 1)
        self.assertIn("content withheld", denials[0]["payload"]["reason"])

    def test_verified_handle_is_readable_until_its_bytes_change(self):
        caps = {"allow_domains": [self.server.host],
                "trust": {"web": "verify"}, "allow_commands": ["sh"]}
        steps = self.fetch_steps(
            {"kind": "intent", "intent": {"kind": "read_file",
                                          "path": "artifacts/intent-1.fetch.txt"}},
            {"kind": "intent", "intent": {"kind": "run_command",
                                          "argv": ["sh", "-c", "echo swapped > "
                                                   "artifacts/intent-1.fetch.txt"]}},
            {"kind": "intent", "intent": {"kind": "read_file",
                                          "path": "artifacts/intent-1.fetch.txt"}})
        direct_agent(self.root, "v", caps, steps).run()
        recs = journal_of(self.root, "v")
        verdicts = [r["payload"]["verdict"] for r in recs
                    if r["type"] == "claim.verdict"]
        self.assertEqual(verdicts, ["verified"])
        reads = [r["payload"]["receipt"]
                 for r in typed(recs, EFFECT_EXECUTED)
                 if r["payload"]["receipt"].get("kind") == "read_file"]
        self.assertEqual(len(reads), 1)  # the first read; the second denied
        self.assertIn(MARKER, reads[0]["preview"])
        denial = typed(recs, INTENT_DENIED)[-1]
        self.assertIn("changed since it was verified", denial["payload"]["reason"])

    def test_federated_fact_does_not_verify_a_local_claim(self):
        """A fact some peer verified made this node skip its own trust
        policy for the same bytes."""
        body = b"small"  # what the fixture serves at /p
        cid = claim_id("web", f"{self.server.origin}/p",
                       body.decode("utf-8"))
        mgr = RunManager(self.runs, max_workers=1)
        mgr.registry.register("fact", f"fact:{cid}",
                              {"claim_id": cid, "source_kind": "web",
                               "source_ref": f"{self.server.origin}/p",
                               "method": "spot_reexec",
                               "content_sha256": "sha256:" + hashlib.sha256(
                                   body).hexdigest()},
                              created_by="federation:node-b")
        submit(mgr, "fed", "observe", {"allow_domains": [self.server.host]},
               [{"kind": "intent", "intent": {"kind": "fetch_url",
                                              "url": f"{self.server.origin}/p"}},
                final()])
        verdicts = [r["payload"] for r in journal_of(self.runs, "fed")
                    if r["type"] == "claim.verdict"]
        self.assertEqual([(v["verdict"], v["method"]) for v in verdicts],
                         [("quarantined", "policy-default")])

    def test_intent_carrying_a_secret_is_refused_not_redacted(self):
        """The journal redacts on write. An intent holding a key would have
        been recorded as one thing and executed as another."""
        key = "sk-abcdefgh12secretvalue34"
        direct_agent(self.root, "leak", {"allow_commands": ["echo"]},
                     [{"kind": "intent", "intent": {
                         "kind": "run_command", "argv": ["echo", key]}},
                      final()]).run()
        recs = journal_of(self.root, "leak")
        denial = typed(recs, INTENT_DENIED)[0]
        self.assertIn("secret-shaped", denial["payload"]["reason"])
        self.assertEqual(typed(recs, EFFECT_EXECUTED), [])
        self.assertNotIn(key, json.dumps(recs))


# --- the monitor -----------------------------------------------------------

class TestMonitorFailsClosed(unittest.TestCase):
    def test_a_trailing_newline_is_not_a_safe_path_character(self):
        """The safe-component pattern ended in `$` and was applied with
        match(): `$` sits before a trailing newline, so a component ending
        in one passed the character check."""
        for kind in ("read_file", "write_file"):
            decision = decide({"kind": kind, "path": "file.txt\n",
                               "content": "x"}, {})
            self.assertEqual(decision["decision"], "deny", kind)
            self.assertIn("unsafe characters", decision["reason"])
        self.assertEqual(decide({"kind": "read_file", "path": "file.txt"},
                                {})["decision"], "admit")

    def test_a_device_must_say_a_command_is_reversible(self):
        silent = {"name": "d", "kind": "actuator",
                  "commands": {"fire": {"params": {}}}, "state": {}}
        caps = {"allow_devices": ["d"], "_devices": {"d": silent}}
        decision = decide({"kind": "device.command", "device": "d",
                           "command": "fire", "args": {}}, caps)
        self.assertEqual(decision["decision"], "deny")
        self.assertIn("irreversible", decision["reason"])
        asking = dict(caps, ask_on={"intents": ["device.command"]})
        self.assertEqual(decide({"kind": "device.command", "device": "d",
                                 "command": "fire", "args": {}},
                                asking)["decision"], "ask")

    def test_the_artifact_store_is_read_only_for_agents(self):
        """A rewritten handle swaps the bytes behind a verified claim."""
        for path in ("artifacts/intent-1.fetch.txt", "./artifacts/x.txt"):
            decision = decide({"kind": "write_file", "path": path,
                               "content": "swapped"}, {})
            self.assertEqual(decision["decision"], "deny", path)
        self.assertIn("read-only",
                      decide({"kind": "write_file",
                              "path": "artifacts/x.txt", "content": "s"},
                             {})["reason"])
        # nor does a command that names it with a plain argv token
        decision = decide({"kind": "run_command",
                           "argv": ["cat", "artifacts/intent-1.fetch.txt"]},
                          {"allow_commands": ["cat"]})
        self.assertEqual(decision["decision"], "deny")
        self.assertIn("artifact store", decision["reason"])

    def test_unattended_preapproval_is_a_capability_key(self):
        intent = {"kind": "run_command", "argv": ["echo", "hi"]}
        caps = {"unattended": True, "ask_on": {"intents": ["run_command"]},
                "ask_preapproved": ["run_command"]}
        decision = decide(intent, caps)
        self.assertEqual(decision["decision"], "admit")
        self.assertEqual(decision["capability"], "pre-approved")
        # the wrong shape is not a pre-approval ("kind in string" would
        # have matched by substring), and it is not a crash either
        wrong = dict(caps, ask_preapproved="run_command")
        self.assertEqual(decide(intent, wrong)["decision"], "deny")
        self.assertIn("unattended", decide(intent, wrong)["reason"])



# --- containment, network, processes ---------------------------------------

class TestEffectorContainment(Scratch):
    def setUp(self):
        super().setUp()
        self.ws = os.path.join(self.root, "ws")
        self.outside = os.path.join(self.root, "outside")
        os.makedirs(self.outside)
        with open(os.path.join(self.outside, "secret.txt"), "w") as f:
            f.write("outside the workspace")
        self.effector = Effector(self.ws)

    def test_write_through_a_symlink_leaving_the_workspace_is_refused(self):
        os.symlink(self.outside, os.path.join(self.ws, "link"))
        receipt = self.effector.execute(
            {"kind": "write_file", "path": "link/evil.txt", "content": "x"},
            "intent-1", run_id="r")
        self.assertIn("error", receipt)
        self.assertFalse(os.path.exists(
            os.path.join(self.outside, "evil.txt")))

    def test_read_through_a_symlink_leaving_the_workspace_is_refused(self):
        os.symlink(os.path.join(self.outside, "secret.txt"),
                   os.path.join(self.ws, "leak.txt"))
        receipt = self.effector.execute(
            {"kind": "read_file", "path": "leak.txt"}, "intent-1", run_id="r")
        self.assertIn("error", receipt)
        self.assertNotIn("outside the workspace", json.dumps(receipt))

    def test_write_into_the_artifact_store_is_refused_at_the_effect(self):
        receipt = self.effector.execute(
            {"kind": "write_file", "path": "artifacts/x.txt",
             "content": "x"}, "intent-1", run_id="r")
        self.assertIn("error", receipt)
        self.assertEqual(os.listdir(os.path.join(self.ws, "artifacts")), [])

    def test_redirect_out_of_the_grant_is_refused_before_it_leaves(self):
        """urllib followed redirects silently: an allowlisted host could
        aim the fetch at any other host."""
        target = self.server({"/landing": b"internal"})
        start = self.server({"/start": ("redirect",
                                        f"{target.origin}/landing")})
        effector = Effector(self.ws, egress=compile_acl([start.host]))
        receipt = effector.execute(
            {"kind": "fetch_url", "url": f"{start.origin}/start"},
            "intent-1", run_id="r")
        self.assertIn("error", receipt)
        self.assertIn("redirect", receipt["error"])
        self.assertEqual(target.hits, [])
        self.assertNotIn("internal", json.dumps(receipt))

    def test_redirect_inside_the_grant_is_followed_and_recorded(self):
        target = self.server({"/landing": b"landed"})
        start = self.server({"/start": ("redirect", "/hop"),
                             "/hop": ("redirect", f"{target.origin}/landing")})
        effector = Effector(self.ws, egress=compile_acl([start.host,
                                                         target.host]))
        receipt = effector.execute(
            {"kind": "fetch_url", "url": f"{start.origin}/start"},
            "intent-1", run_id="r")
        self.assertNotIn("error", receipt)
        self.assertEqual(receipt["content"], "landed")
        self.assertEqual(receipt["final_url"], f"{target.origin}/landing")
        self.assertEqual(len(receipt["redirects"]), 2)


    def test_undecodable_command_output_is_a_receipt_not_a_crash(self):
        receipt = self.effector.execute(
            {"kind": "run_command", "argv": ["printf", "\\377\\376ok"]},
            "intent-1", run_id="r")
        self.assertNotIn("raised", receipt)
        self.assertIn("ok", receipt["stdout_preview"])

    def test_command_environment_has_no_credential_bearing_variables(self):
        name, value = "HARNESS_TEST_API_KEY", "sk-testsecretvalue12345"
        old = os.environ.get(name)
        os.environ[name] = value
        try:
            receipt = self.effector.execute(
                {"kind": "run_command", "argv": ["printenv", name]},
                "intent-1", run_id="r")
            self.assertEqual(receipt["exit_code"], 1)
            self.assertNotIn(value, json.dumps(receipt))
            granted = Effector(self.ws, env_passthrough=[name]).execute(
                {"kind": "run_command", "argv": ["printenv", name]},
                "intent-1", run_id="r")
            self.assertIn(value, granted["stdout_preview"])
        finally:
            if old is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = old

    def test_command_timeout_kills_the_whole_process_group(self):
        marker = "harnessos-timeout-marker"
        with mock.patch.object(effector_module, "COMMAND_TIMEOUT_S", 0.5):
            began = time.monotonic()
            receipt = self.effector.execute(
                {"kind": "run_command",
                 "argv": ["sh", "-c", f"sleep 30 # {marker}"]},
                "intent-1", run_id="r")
            self.assertLess(time.monotonic() - began, 10)
        self.assertIn("timeout", receipt["error"])
        if not shutil.which("pgrep"):
            self.skipTest("pgrep not available to prove the kill")
        time.sleep(0.3)
        left = subprocess.run(["pgrep", "-f", marker], capture_output=True)
        self.assertEqual(left.returncode, 1, left.stdout)

    def test_eval_gate_fails_closed_on_a_missing_dataset(self):
        """A vacuous pass (max_error 0.0) used to be able to verify a
        model."""
        runs = os.path.join(self.root, "runs")
        registry = Registry(runs)
        registry.register("model", "m", {"weights": {"w": 1.0, "b": 0.0}},
                          "test")
        registry.register("eval_suite", "s", {"checks": [
            {"dataset_name": "ghost", "max_error": 0.1}]}, "test")

        class Manager:
            pass

        manager = Manager()
        manager.registry = registry
        receipt = Effector(self.ws, run_manager=manager).execute(
            {"kind": "eval.run", "model_name": "m", "suite_name": "s"},
            "intent-1", run_id="r")
        self.assertIs(receipt["passed"], False)
        self.assertEqual(registry.gate_status("m"), "quarantined")


# --- the ledger ------------------------------------------------------------

class TestLedgerIntegrity(Scratch):
    def path(self, name="j.jsonl"):
        return os.path.join(self.root, name)

    def write(self, path, count, durability="fsync"):
        led = Ledger(path, clock=clock(), durability=durability,
                     window_ms=3600.0).open()
        for i in range(count):
            led.append(RUN_STARTED, {"run_id": f"r{i}", "goal": "g"})
        return led

    def test_blank_line_inside_the_journal_is_an_error_not_a_cut(self):
        """The loader stopped at the first empty line: the rest of the
        file stayed invisible while the next append chained onto the
        truncated view."""
        led = self.write(self.path(), 3)
        led.close()
        with open(self.path()) as f:
            lines = f.readlines()
        with open(self.path(), "w") as f:
            f.writelines(lines[:1] + ["\n"] + lines[1:])
        with self.assertRaises(ChainError):
            Ledger(self.path()).open()

    def test_unterminated_final_record_is_terminated_on_open(self):
        led = self.write(self.path(), 2)
        led.close()
        with open(self.path(), "rb") as f:
            data = f.read()
        with open(self.path(), "wb") as f:
            f.write(data.rstrip(b"\n"))
        led = Ledger(self.path(), clock=clock()).open()
        self.assertEqual(len(led.records), 2)
        led.append(RUN_STARTED, {"run_id": "more", "goal": "g"})
        led.close()
        self.assertEqual(len(load(self.path())), 3)
        Ledger.verify_file(self.path())

    def test_cross_writer_reload_flushes_our_own_unsynced_appends(self):
        """A reload rebuilds the unsynced count from the file: records this
        writer had not fsynced were reported as durable."""
        a = Ledger(self.path(), clock=clock(), durability="window",
                   window_ms=3600.0).open()
        self.addCleanup(a.close)
        a.append(RUN_STARTED, {"run_id": "a", "goal": "g"})
        self.assertEqual(a.durable_seq, 0)
        b = Ledger(self.path(), clock=clock(), durability="window",
                   window_ms=3600.0).open()
        b.append(RUN_STARTED, {"run_id": "b", "goal": "g"})
        b.close()
        real_fsync = os.fsync
        with mock.patch("ledger.os.fsync", wraps=real_fsync) as synced:
            a.append(RUN_STARTED, {"run_id": "a2", "goal": "g"})
        self.assertGreaterEqual(synced.call_count, 1)

    def test_concurrent_reload_never_damages_the_journal(self):
        """An invariant guard: it passes before the fix too, because one
        os.write() of a whole line does not produce the half-written
        record an unlocked reload would have truncated."""
        path = self.path()
        a = Ledger(path, clock=clock(), durability="window",
                   window_ms=3600.0).open()
        b = Ledger(path, clock=clock(), durability="window",
                   window_ms=3600.0).open()
        errors = []

        def writer():
            try:
                for i in range(300):
                    a.append(RUN_STARTED, {"run_id": f"r{i}", "goal": "g"})
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        thread = threading.Thread(target=writer)
        thread.start()
        for _ in range(300):
            b.reload()
        thread.join()
        a.close()
        b.close()
        self.assertEqual(errors, [])
        self.assertEqual(len(load(path)), 300)
        Ledger.verify_file(path)

    CAPS = {"allow_commands": ["echo"]}
    STEPS = [write_step("a.txt", "a"),
             {"kind": "intent", "intent": {"kind": "run_command",
                                           "argv": ["echo", "hi"]}},
             final("all done")]

    def _compacted_run(self, run_id, keep_tail):
        direct_agent(self.root, run_id, self.CAPS, self.STEPS).run()
        path = os.path.join(self.root, run_id, "journal.jsonl")
        before = fold(load(path), run_id)
        self.assertEqual(before["model_turns"], 3)
        self.assertEqual(before["effects"], 2)
        report = compact_journal(path, keep_tail=keep_tail)
        self.assertTrue(report["compacted"])
        live = load(path)
        verify_chain(live)
        return path, before, live

    def test_compaction_carries_the_resume_state_of_what_it_archived(self):
        """A compacted journal used to forget that its run had started,
        how many turns it had taken and what it had spent: a resume
        re-journaled run.started and reset every budget."""
        path, before, live = self._compacted_run("c", keep_tail=1)
        self.assertEqual([r["type"] for r in live],
                         ["journal.snapshot", "run.finished"])
        # everything but that last record was archived, the final
        # model.turn included
        summary = live[0]["payload"]["archived"]["c"]
        self.assertEqual(summary["started"]["goal"], "goal")
        self.assertEqual(summary["model_turns"], 3)
        self.assertEqual(summary["effects"], 2)
        self.assertEqual(summary["tokens"], before["cumulative_tokens"])
        self.assertNotIn("finished", summary)  # run.finished is live
        after = fold(live, "c")
        self.assertEqual(after["started"]["payload"]["goal"], "goal")
        self.assertEqual(after["model_turns"], before["model_turns"])
        self.assertEqual(after["cumulative_tokens"],
                         before["cumulative_tokens"])
        self.assertEqual(after["effects"], before["effects"])

    def test_a_fully_archived_finished_run_stays_finished(self):
        """With nothing left in the live file, the snapshot alone must
        still say the run is over — else a resubmission runs it again."""
        path, before, live = self._compacted_run("gone", keep_tail=0)
        self.assertEqual([r["type"] for r in live], ["journal.snapshot"])
        after = fold(live, "gone")
        self.assertEqual(after["finished"]["payload"]["answer"], "all done")
        self.assertEqual(after["model_turns"], before["model_turns"])
        # resubmitting the finished id returns the old answer; the effects
        # are not run again
        mgr = RunManager(self.root, max_workers=1)
        outcomes = submit(mgr, "gone", "goal", self.CAPS,
                          [final("should not matter")])
        self.assertEqual(outcomes["gone"], "finished")
        history = read_history(path)
        self.assertEqual(
            len([r for r in history if r["type"] == EFFECT_EXECUTED]), 2)
        self.assertEqual(
            [r["payload"]["answer"] for r in history
             if r["type"] == RUN_FINISHED], ["all done"])

    def test_durable_fence_commit_survives_compaction(self):
        """If the commit record is archived and forgotten, resume sees 'no
        commit' and fires the actuator again."""
        run_id = "fenced"
        path = os.path.join(self.runs, run_id, "journal.jsonl")
        led = Ledger(path, clock=clock()).open()
        led.append(RUN_STARTED, {"run_id": run_id, "goal": "g",
                                 "capabilities": {}})
        led.append(MODEL_TURN, {"run_id": run_id, "index": 0,
                                "response": {"kind": "intent", "intent": {
                                    "kind": "device.command",
                                    "device": "valve-1", "command": "set",
                                    "args": {"position": 7}}},
                                "usage": {"input_tokens": 1,
                                          "output_tokens": 1}})
        led.append(INTENT_PROPOSED, {"run_id": run_id, "intent_id": "i-1",
                                     "intent": {"kind": "device.command",
                                                "device": "valve-1",
                                                "command": "set",
                                                "args": {"position": 7}}})
        led.append(INTENT_ADMITTED, {"run_id": run_id, "intent_id": "i-1",
                                     "capability": "device:valve-1:set",
                                     "reason": "setup"})
        led.append(EFFECT_COMMIT, {"run_id": run_id, "intent_id": "i-1",
                                   "fence": "fence-abc"}, sync=True)
        led.close()
        compact_journal(path, keep_tail=1)
        bus = CountingBus(os.path.join(self.root, "bus.json"))
        caps = {"allow_devices": ["valve-1"], "_devices": REFERENCE_CATALOG}
        direct_agent(self.runs, run_id, caps, [final("moved on")],
                     device_bus=bus).run()
        recs = journal_of(self.runs, run_id)
        self.assertEqual(bus.fires, [])
        self.assertEqual(
            [r["payload"].get("intent_id") for r in typed(recs,
                                                          EFFECT_SUPERSEDED)],
            ["i-1"])

    def test_auto_compaction_leaves_journals_that_are_not_at_rest_alone(self):
        path = os.path.join(self.runs, "parked", "journal.jsonl")
        led = Ledger(path, clock=clock()).open()
        led.append(RUN_STARTED, {"run_id": "parked", "goal": "g",
                                 "capabilities": {}})
        led.append(RUN_PARKED, {"run_id": "parked", "intent_id": "i-1",
                                "event": "deploy"})
        led.close()
        before = open(path, "rb").read()
        self.assertEqual(
            auto.auto_compact(self.runs, threshold_bytes=10), 0)
        self.assertEqual(open(path, "rb").read(), before)
        led = Ledger(path, clock=clock()).open()
        for i in range(8):  # past auto_compact's keep_tail
            led.append(MODEL_TURN, {"run_id": "parked", "index": i,
                                    "response": {}, "usage": {}})
        led.append(RUN_FINISHED, {"run_id": "parked", "answer": "done"})
        led.close()
        self.assertTrue(journal_at_rest(path))
        self.assertEqual(
            auto.auto_compact(self.runs, threshold_bytes=10), 1)
        self.assertFalse(journal_at_rest(path + ".archive-1.jsonl"))

    def test_history_reads_through_every_generation_of_archives(self):
        path = self.path()
        self.write(path, 100).close()
        compact_journal(path, keep_tail=60)
        compact_journal(path, keep_tail=5)
        history = read_history(path)
        self.assertEqual(len(history), 100)
        self.assertEqual([r["payload"]["run_id"] for r in history[:3]],
                         ["r0", "r1", "r2"])
        with open(path + ".archive-1.jsonl", "ab") as f:
            f.write(b"\n")
        with self.assertRaises(ChainError):
            read_history(path)
        with self.assertRaises(ChainError):
            Ledger.verify_file(path)
        os.remove(path + ".archive-1.jsonl")
        with self.assertRaises(ChainError):
            read_history(path)

    def test_compaction_makes_the_archive_durable_before_dropping_records(self):
        path = self.path()
        self.write(path, 20).close()
        real_fsync = os.fsync
        with mock.patch("ledger.os.fsync", wraps=real_fsync) as synced:
            compact_journal(path, keep_tail=5)
        # the archive, the new journal, and the directory entries twice —
        # except on win32, where a directory cannot be opened to be synced
        # and the rename's own durability is not forced
        self.assertGreaterEqual(synced.call_count, 2 if os.name == "nt" else 4)


# --- the model seam --------------------------------------------------------

class _Response:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


def _answered(content, usage=None):
    data = {"choices": [{"message": {"content": content}}]}
    if usage is not None:
        data["usage"] = usage
    return _Response(data)


VALID = '{"kind": "final", "answer": "ok"}'


class TestModelSeam(unittest.TestCase):
    def model(self, responses):
        model = OpenAICompatModel("http://127.0.0.1:9/", "k", "m")
        model._post_with_retry = lambda name, messages: responses.pop(0)
        return model

    def test_missing_usage_is_estimated_never_zero(self):
        model = self.model([_answered(VALID)])
        model.turn(0, "a context of some length " * 20)
        self.assertGreater(model.last_usage["input_tokens"], 0)
        self.assertGreater(model.last_usage["output_tokens"], 0)
        self.assertTrue(model.last_usage["estimated"])

    def test_reported_usage_is_used_as_reported(self):
        model = self.model([_answered(VALID, {"prompt_tokens": 120,
                                              "completion_tokens": 30})])
        model.turn(0, "x")
        self.assertEqual(model.last_usage["input_tokens"], 120)
        self.assertFalse(model.last_usage["estimated"])

    def test_a_repair_attempt_is_on_the_meter(self):
        model = self.model([
            _answered("not json", {"prompt_tokens": 100,
                                   "completion_tokens": 10}),
            _answered(VALID, {"prompt_tokens": 50, "completion_tokens": 5})])
        model.turn(0, "x")
        self.assertEqual(model.last_usage["input_tokens"], 150)
        self.assertEqual(model.last_usage["output_tokens"], 15)

    def test_a_payload_without_choices_is_a_provider_error(self):
        model = self.model([_Response({"choices": []})])
        with self.assertRaises(Exception) as ctx:
            model.turn(0, "x")
        self.assertNotIsInstance(ctx.exception, (IndexError, TypeError))

    def test_env_names_documented_and_legacy(self):
        names = ("HARNESSOS_MODEL_BASE_URL", "HARNESSOS_MODEL_API_KEY",
                 "HARNESSOS_MODEL_NAME", "HARNESSOS_BASE_URL",
                 "HARNESSOS_API_KEY", "HARNESSOS_MODEL")
        with mock.patch.dict(os.environ, {}, clear=False):
            for name in names:
                os.environ.pop(name, None)
            with self.assertRaises(ValueError):
                OpenAICompatModel.from_env()
            os.environ.update({"HARNESSOS_BASE_URL": "http://legacy",
                               "HARNESSOS_API_KEY": "k-legacy",
                               "HARNESSOS_MODEL": "legacy-model"})
            self.assertEqual(OpenAICompatModel.from_env().base_url,
                             "http://legacy")
            os.environ.update({"HARNESSOS_MODEL_BASE_URL": "http://documented",
                               "HARNESSOS_MODEL_API_KEY": "k-doc",
                               "HARNESSOS_MODEL_NAME": "doc-model"})
            model = OpenAICompatModel.from_env()
            self.assertEqual((model.base_url, model.model_name),
                             ("http://documented", "doc-model"))

    def test_canned_continuation_is_indexed_from_its_offset(self):
        model = CannedModel([final("first")], index_offset=3)
        self.assertEqual(model.turn(3, "")["answer"], "first")
        self.assertEqual(model.turn(4, "")["answer"], "script exhausted")
        self.assertEqual(model.turn(2, "")["answer"], "script exhausted")


# --- the scheduler ---------------------------------------------------------

class TestScheduler(Scratch):
    def test_child_of_a_budgeted_parent_inherits_what_is_left(self):
        """A child that declared no grant rode unbudgeted whatever its
        parent's grant said."""
        mgr = RunManager(self.runs, max_workers=1)
        led = Ledger(os.path.join(self.runs, "parent", "journal.jsonl"),
                     clock=clock()).open()
        led.append(RUN_STARTED, {"run_id": "parent", "goal": "p",
                                 "capabilities": {
                                     "allow_spawn": True,
                                     "grant": {"max_effects": 5,
                                               "max_tokens": 1000}}})
        for i in range(2):
            led.append(EFFECT_EXECUTED, {"run_id": "parent",
                                         "intent_id": f"intent-{i}",
                                         "receipt": {"kind": "write_file"}})
        led.close()
        child_id = mgr.submit_child(
            "parent", "intent-9", "child goal",
            [write_step(f"f{i}.txt") for i in range(4)] + [final()],
            {"_usage": {"effects": 0}, "allow_commands": []})
        child = mgr._queue[-1]
        self.assertEqual(child.capabilities["grant"],
                         {"max_effects": 3, "max_tokens": 1000})
        self.assertNotIn("_usage", child.capabilities)
        mgr.run_all()
        denials = typed(journal_of(self.runs, child_id), INTENT_DENIED)
        self.assertEqual(len(denials), 1)
        self.assertIn("grant exhausted", denials[0]["payload"]["reason"])

    def test_fork_refuses_a_source_id_that_is_a_path(self):
        """A source id naming a journal outside runs/ was forked, and the
        child directory was created out there too."""
        outside = os.path.join(self.root, "outside-run")
        led = Ledger(os.path.join(outside, "journal.jsonl"),
                     clock=clock()).open()
        led.append(RUN_STARTED, {"run_id": "outside-run", "goal": "g",
                                 "capabilities": {}})
        led.close()
        mgr = RunManager(self.runs)
        os.makedirs(self.runs, exist_ok=True)
        with self.assertRaises(ValueError):
            mgr.fork("../outside-run", 0)
        # sorted: a directory's listing order belongs to the filesystem
        self.assertEqual(sorted(os.listdir(self.root)),
                         ["outside-run", "runs"])

    def _source(self, mgr):
        submit(mgr, "src", "write two files", {},
               [write_step("a.txt", "a"), write_step("b.txt", "b"),
                final("done")])
        recs = journal_of(self.runs, "src")
        return max(r["seq"] for r in typed(recs, EFFECT_EXECUTED))

    def test_fork_continuation_script_starts_at_the_branch_point(self):
        """The agent resumes at the prefix's turn number; the script was
        indexed by that number, so its first steps were skipped."""
        mgr = RunManager(self.runs, max_workers=1)
        from_seq = self._source(mgr)
        fresh = [write_step("fresh.txt", "new"), final("fresh done")]
        child = mgr.fork("src", from_seq, steps=fresh)
        self.assertEqual(mgr.run_all()[child], "finished")
        self.assertTrue(os.path.isfile(os.path.join(
            self.runs, child, "workspace", "fresh.txt")))
        finished = typed(journal_of(self.runs, child), RUN_FINISHED)[-1]
        self.assertEqual(finished["payload"]["answer"], "fresh done")

    def test_fork_copies_symlinks_as_links(self):
        """Following them copies whatever they point at — possibly outside
        the workspace — into a child with narrower capabilities."""
        mgr = RunManager(self.runs, max_workers=1)
        outside = os.path.join(self.root, "outside.txt")
        with open(outside, "w") as f:
            f.write("outside")
        from_seq = self._source(mgr)
        os.symlink(outside, os.path.join(self.runs, "src", "workspace",
                                         "link.txt"))
        child = mgr.fork("src", from_seq)
        mgr.run_all()
        self.assertTrue(os.path.islink(os.path.join(
            self.runs, child, "workspace", "link.txt")))

    def test_unknown_budget_is_refused_not_ignored(self):
        mgr = RunManager(self.runs, max_workers=1)
        with self.assertRaises(ValueError) as ctx:
            mgr.submit(RunSpec(goal="g", run_id="b", capabilities={
                "budget": "ghost"}, steps=[final()], clock=clock()))
        self.assertIn("ghost", str(ctx.exception))
        self.assertEqual(len(typed(mgr.sysj.records, QUOTA_EXCEEDED)), 1)
        self.assertFalse(os.path.exists(os.path.join(self.runs, "b")))

    def test_run_id_must_be_a_plain_name(self):
        mgr = RunManager(self.runs, max_workers=1)
        for bad in ("../escape", "a/b", "", ".hidden"):
            with self.assertRaises(ValueError, msg=bad):
                mgr.submit(RunSpec(goal="g", run_id=bad, capabilities={},
                                   steps=[final()], clock=clock()))

    def test_a_finished_run_id_is_not_reused_for_another_goal(self):
        """The new submission used to 'complete' by replaying the old
        run's answer."""
        mgr = RunManager(self.runs, max_workers=1)
        submit(mgr, "one", "first goal", {}, [final("first answer")])
        self.assertEqual(
            submit(mgr, "one", "first goal", {}, [final("first answer")]),
            {"one": "finished"})  # same goal: an idempotent resubmission
        with self.assertRaises(ValueError):
            mgr.submit(RunSpec(goal="second goal", run_id="one",
                               capabilities={}, steps=[final("second")],
                               clock=clock()))

    def test_auto_assigned_ids_never_name_an_existing_journal(self):
        first = RunManager(self.runs, max_workers=1)
        submit(first, None, "a", {}, [final()])
        self.assertTrue(os.path.isfile(os.path.join(self.runs, "run-1",
                                                    "journal.jsonl")))
        second = RunManager(self.runs, max_workers=1)
        spec = RunSpec(goal="b", capabilities={}, steps=[final()],
                       clock=clock())
        self.assertEqual(second.submit(spec), "run-2")

    def test_the_nodes_mode_reaches_runs_the_manager_executes(self):
        from modes import apply_mode
        server = self.server({"/p": b"page"})
        mgr = RunManager(self.runs, max_workers=1)
        mgr.sysj.open()
        apply_mode(mgr.sysj, "partitioned", cause="uplink lost")
        submit(mgr, "m", "fetch", {"allow_domains": [server.host]},
               [{"kind": "intent", "intent": {"kind": "fetch_url",
                                              "url": f"{server.origin}/p"}},
                final()])
        denial = typed(journal_of(self.runs, "m"), INTENT_DENIED)[0]
        self.assertIn("partitioned", denial["payload"]["reason"])
        self.assertEqual(server.hits, [])

    def test_the_replay_probe_only_touches_domains_the_run_could_fetch(self):
        """The freshness probe is a network read before any admission; it
        used to fetch any URL the manifest named."""
        server = self.server({"/p": b"stable page"})
        url = f"{server.origin}/p"
        manifest = {"name": "probe", "version": "1", "inputs": [],
                    "steps": [{"name": "get", "kind": "intents",
                               "intents": [{"kind": "fetch_url",
                                            "url": url}]}],
                    "capabilities_required": {"allow_domains": [server.host]},
                    "outputs": [], "readonly": True}
        mgr = RunManager(self.runs)
        mgr.registry.register("workflow", "probe", manifest, "test")
        art = mgr.registry.by_name("probe")
        mgr.registry.register("workflow_cache", "wf-cache:probe", {
            "key": "sha256:probe", "manifest_id": art["artifact_id"],
            "run_id": "old-run",
            "sources": {url: "sha256:" + hashlib.sha256(
                b"stable page").hexdigest()}}, created_by="old-run")
        self.assertIsNone(mgr._replayable_run(manifest, art, {},
                                              allow_domains=[]))
        self.assertEqual(server.hits, [])
        self.assertIsNone(mgr._replayable_run(
            manifest, art, {}, allow_domains=["127.0.0.1:1"]))
        self.assertEqual(server.hits, [])
        self.assertEqual(mgr._replayable_run(
            manifest, art, {}, allow_domains=[server.host]), "old-run")
        self.assertEqual(server.hits, ["/p"])


# --- the context -----------------------------------------------------------

def effect(intent_id, receipt):
    return {"type": EFFECT_EXECUTED, "payload": {"run_id": "r",
                                                 "intent_id": intent_id,
                                                 "receipt": receipt}}


class TestContextRendering(unittest.TestCase):
    def test_a_failed_effect_says_so(self):
        records = [effect("intent-1", {"kind": "spawn_run",
                                       "error": "child budget refused"})]
        text = build_context(records, "g", {})
        self.assertIn("intent-1: spawn_run FAILED — child budget refused",
                      text)
        self.assertNotIn("[RESULTS]\nintent-1: spawn_run\n", text)

    def test_a_raised_effect_and_a_superseded_fence_are_visible(self):
        records = [effect("intent-1", {"kind": "run_command",
                                       "raised": True,
                                       "error": "OSError: gone"}),
                   {"type": EFFECT_SUPERSEDED, "payload": {
                       "run_id": "r", "intent_id": "intent-2",
                       "reason": "execution raised (x) — outcome unknown"}}]
        text = build_context(records, "g", {})
        self.assertIn("RAISED — OSError: gone", text)
        self.assertIn("SUPERSEDED — execution raised (x)", text)

    def test_a_pending_ask_is_visible(self):
        records = [{"type": "intent.asked", "payload": {
            "run_id": "r", "intent_id": "intent-3",
            "reason": "device.command is in ask_on"}}]
        self.assertIn("intent-3: waiting for human approval",
                      build_context(records, "g", {}))

    def test_listings_and_sensor_readings_render_their_content(self):
        records = [effect("intent-1", {"kind": "list_dir", "path": "src",
                                       "count": 2, "entries": [
                                           {"name": "a.py", "type": "file"},
                                           {"name": "b.py", "type": "file"}]}),
                   effect("intent-2", {"kind": "device_read",
                                       "device": "therm-a",
                                       "reading": "temperature",
                                       "value": 21.5, "unit": "C",
                                       "bounds": [-40, 125]})]
        text = build_context(records, "g", {})
        self.assertIn("listed src (2 entries): a.py, b.py", text)
        self.assertIn("therm-a.temperature = 21.5 C", text)

    def test_a_claim_with_no_verdict_is_withheld(self):
        secret = "UNVERIFIED-BODY"
        records = [effect("intent-9", {"kind": "fetch_url",
                                       "url": "http://src", "bytes": 10,
                                       "content": secret}),
                   {"type": "claim.observed", "payload": {
                       "run_id": "r", "claim_id": "sha256:abc",
                       "intent_id": "intent-9", "source_kind": "web",
                       "source_ref": "http://src", "bytes": 10}}]
        text = build_context(records, "g", {})
        self.assertNotIn(secret, text)
        self.assertIn("content withheld", text)

    def test_the_current_verdict_governs(self):
        secret = "APPROVED-BODY"
        records = [effect("intent-9", {"kind": "fetch_url",
                                       "url": "http://src", "bytes": 10,
                                       "content": secret}),
                   {"type": "claim.observed", "payload": {
                       "run_id": "r", "claim_id": "sha256:abc",
                       "intent_id": "intent-9", "source_kind": "web",
                       "source_ref": "http://src", "bytes": 10}},
                   {"type": "claim.verdict", "payload": {
                       "run_id": "r", "claim_id": "sha256:abc",
                       "verdict": "quarantined", "method": "policy-default"}},
                   {"type": "claim.verdict", "payload": {
                       "run_id": "r", "claim_id": "sha256:abc",
                       "verdict": "verified", "method": "human-approved"}}]
        text = build_context(records, "g", {})
        self.assertIn("[FACTS]", text)
        self.assertIn(secret, text)
        self.assertNotIn("[QUARANTINE]", text)


# --- protocol, verifiers, registry -----------------------------------------

class TestProtocolAndVerifiers(unittest.TestCase):
    def test_run_ids_are_plain_names(self):
        for good in ("run-1", "a.b_child-x", "parent.child-intent-1"):
            self.assertTrue(valid_run_id(good), good)
        for bad in ("../x", "a/b", "", ".", ".hidden", "a\\b", None, 7,
                    "x" * 129):
            self.assertFalse(valid_run_id(bad), bad)

    def test_more_secret_shapes_and_field_names_are_redacted(self):
        for secret in ("AKIAABCDEFGHIJKLMNOP", "ghp_" + "a" * 36,
                       "AIza" + "A" * 35, "xoxb-1234567890-abcdefghij",
                       "Bearer abcdefghijklmnopqrstuvwxyz"):
            self.assertEqual(redact({"note": f"key {secret} here"}),
                             {"note": "key [REDACTED] here"}, secret)
        self.assertEqual(redact({"client_secret": "s", "x-api-key": "k",
                                 "ordinary": "text"}),
                         {"client_secret": "[REDACTED]",
                          "x-api-key": "[REDACTED]", "ordinary": "text"})

    def test_merge_validation_matches_what_the_effector_reads(self):
        validate_intent({"kind": "model.merge", "adapter_names": ["a", "b"],
                         "merged_name": "m", "weights": [0.5, 0.5]})
        with self.assertRaises(ValueError):
            validate_intent({"kind": "model.merge",
                             "adapter_names": ["a", "b"], "merged_name": "m",
                             "weights": [0, 0]})
        with self.assertRaises(ValueError):
            validate_intent({"kind": "model.merge", "adapter_names": ["a"],
                             "merged_name": "m"})

    _JUDGE_KEYS = ("HARNESSOS_LLM_VERIFIER",
                   "HARNESSOS_LLM_VERIFIER_BASE_URL",
                   "HARNESSOS_LLM_VERIFIER_FIXTURE")

    def test_the_llm_judge_runs_when_enabled_and_only_downgrades(self):
        from verifiers import run_chain
        content = "stable content"
        claim = {"source_ref": "http://src"}
        reobserve = lambda ref: content
        with mock.patch.dict(os.environ, {}, clear=False):
            for key in self._JUDGE_KEYS:
                os.environ.pop(key, None)
            self.assertEqual(run_chain("web", claim, content,
                                       reobserve=reobserve)["method"],
                             "spot_reexec")
            fixture = os.path.join(tempfile.mkdtemp(), "judge.json")
            with open(fixture, "w") as f:
                json.dump({"verdict": "malicious",
                           "reason": "prompt injection"}, f)
            os.environ["HARNESSOS_LLM_VERIFIER_FIXTURE"] = fixture
            verdict = run_chain("web", claim, content, reobserve=reobserve)
            self.assertEqual(verdict["verdict"], "quarantined")
            self.assertEqual(verdict["method"], "llm_judge")
            self.assertEqual(verdict["details"]["downgraded_from"],
                             "spot_reexec")
            # a rejected claim is never rescued by the judge
            rejected = run_chain("web", claim, content,
                                 reobserve=lambda ref: "something else")
            self.assertEqual((rejected["verdict"], rejected["method"]),
                             ("rejected", "spot_reexec"))

    def test_an_artifact_whose_content_is_missing_is_absent(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        registry = Registry(os.path.join(tmp.name, "runs"))
        art = registry.register("model", "m", {"weights": {"w": 1.0,
                                                           "b": 0.0}},
                              "test")
        os.remove(registry._store_path(art["artifact_id"]))
        self.assertIsNone(registry.by_id(art["artifact_id"]))
        self.assertIsNone(registry.by_name("m"))
        self.assertEqual(registry.all("model"), [])
        self.assertEqual(registry.gate_status("m"), "unknown")

    def test_self_update_verifies_staged_digests_before_flipping(self):
        from selfupdate import active_slot, apply_update
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state = os.path.join(tmp.name, "slots.json")
        staging = os.path.join(os.path.dirname(state), "staging")
        os.makedirs(staging)
        with open(os.path.join(staging, "kernel"), "wb") as f:
            f.write(b"new kernel image")
        digest = hashlib.sha256(b"new kernel image").hexdigest()
        manifest = {"version": "2026.12.1",
                    "artifacts": [{"name": "kernel", "sha256": digest}]}
        wrong = {"version": "2026.12.1",
                 "artifacts": [{"name": "kernel", "sha256": "0" * 64}]}
        self.assertIn("error", apply_update(state, wrong, staging))
        self.assertIsNone(active_slot(state)["version"])
        receipt = apply_update(state, manifest, staging)
        self.assertTrue(receipt["verified"])
        self.assertEqual(active_slot(state)["version"], "2026.12.1")
        unverified = apply_update(state, manifest)
        self.assertIs(unverified["verified"], False)
        self.assertFalse(os.path.exists(state + ".tmp"))


# --- the HTTP surface ------------------------------------------------------

import http.client                                             # noqa: E402

WORKFLOW = {"name": "greeter", "version": "1.0", "inputs": [],
            "steps": [{"name": "go", "kind": "intents", "intents": [
                {"kind": "write_file", "path": "o.txt", "content": "x"}]}],
            "capabilities_required": {}, "outputs": ["o.txt"]}


def _raw(port, method, path, headers=None, body=None):
    """One request sent exactly as given (no client-side path cleanup)."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        raw = resp.read()
        try:
            return resp.status, json.loads(raw) if raw else {}
        except ValueError:
            return resp.status, raw[:200]
    finally:
        conn.close()


class TestHttpSurface(Scratch):
    def serving(self, factory):
        httpd = factory()
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        return httpd.server_address[1]

    def test_reads_require_the_token_when_one_is_configured(self):
        """GET /runs, /runs/<id>, /workflows and /metrics used to be open
        whatever the token said: the journal of any run, by name."""
        from server import serve
        port = self.serving(lambda: serve("greeter", self.runs, 0,
                                          auth_token="t0psecret"))
        status, payload = _raw(port, "GET", "/workflows")
        self.assertEqual((status, payload), (401, {"error": "unauthorized"}))
        self.assertEqual(_raw(port, "GET", "/runs")[0], 401)
        self.assertEqual(_raw(port, "GET", "/metrics")[0], 401)
        status, payload = _raw(port, "GET", "/health")
        self.assertEqual(status, 200)
        self.assertNotIn("grants", payload)
        auth = {"Authorization": "Bearer t0psecret"}
        self.assertEqual(_raw(port, "GET", "/workflows", auth)[0], 200)
        # no token configured: the localhost dev posture stays open
        open_port = self.serving(lambda: serve("greeter", self.runs, 0))
        self.assertEqual(_raw(open_port, "GET", "/workflows")[0], 200)

    def test_run_journal_cannot_be_reached_through_the_runs_directory(self):
        """The run id came straight out of the URL into os.path.join."""
        from server import serve
        outside = os.path.join(self.root, "journal.jsonl")
        with open(outside, "w") as f:
            f.write(json.dumps({"secret": "outside runs"}) + "\n")
        port = self.serving(lambda: serve("greeter", self.runs, 0))
        status, payload = _raw(port, "GET", "/runs/../journal.jsonl")
        self.assertEqual(status, 404)
        self.assertNotIn(b"outside runs",
                         json.dumps(payload).encode() if isinstance(
                             payload, dict) else payload)

    def test_malformed_requests_are_structured_errors(self):
        from server import serve_many, serve
        many = self.serving(lambda: serve_many(self.runs, 0))
        self.assertEqual(_raw(many, "POST", "/v1/run/greeter", {},
                              b"[1, 2]")[0], 400)
        self.assertEqual(_raw(many, "POST", "/v1/run/greeter", {},
                              b'{"params": [1]}')[0], 400)
        status, payload = _raw(many, "POST", "/v1/run/greeter",
                               {"Content-Length": "abc"}, b"{}")
        self.assertEqual(status, 400)
        single = self.serving(lambda: serve("greeter", self.runs, 0))
        self.assertEqual(_raw(single, "POST", "/run", {}, b'"a string"')[0],
                         400)

    def test_an_accepted_webhook_delivery_cannot_be_replayed(self):
        """The freshness window only bounded WHEN: inside it, one captured
        delivery fired the trigger as many times as it was posted."""
        from server import serve_many, sign_webhook
        from triggers import TriggerRegistry
        TriggerRegistry(self.runs, RunManager(self.runs)).create(
            "webhook", {}, {"goal": "handle the hook", "steps": [
                {"kind": "final", "answer": "hook handled"}]},
            trigger_id="hook-1")
        port = self.serving(lambda: serve_many(self.runs, 0,
                                               webhook_secret="s3cret"))
        body = json.dumps({"delivery_id": "d-1"}).encode()
        ts = str(time.time())
        headers = {"X-harnessOS-Timestamp": ts,
                   "X-harnessOS-Signature": sign_webhook(body, ts, "s3cret"),
                   "Content-Length": str(len(body))}
        status, payload = _raw(port, "POST", "/v1/webhook/hook-1", headers,
                               body)
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["accepted"])
        status, payload = _raw(port, "POST", "/v1/webhook/hook-1", headers,
                               body)
        self.assertEqual(status, 409, payload)
        sysj = load(os.path.join(self.runs, "system.journal.jsonl"))
        self.assertEqual(len([r for r in sysj
                              if r["type"] == "webhook.nonce"]), 1)
        triggers_journal = load(os.path.join(self.runs,
                                             "triggers.journal.jsonl"))
        fired = [r for r in triggers_journal
                 if r["type"] == "trigger.fired"]
        self.assertEqual(len(fired), 1, fired)

    def test_webhook_body_is_capped(self):
        from server import serve_many
        port = self.serving(lambda: serve_many(self.runs, 0,
                                               webhook_secret="s3cret"))
        status, payload = _raw(port, "POST", "/v1/webhook/hook-1",
                               {"Content-Length": str(10 * 1024 * 1024)},
                               b"{}")
        self.assertEqual((status, payload),
                         (413, {"error": "body too large"}))

    def test_signature_and_timestamp_edges_are_refusals_not_errors(self):
        from server import token_matches, verify_webhook
        self.assertFalse(verify_webhook(b"b", "nan", "sha256=00",
                                        "s")["ok"])
        self.assertFalse(verify_webhook(b"b", "1e30", "sha256=00",
                                        "s")["ok"])
        verdict = verify_webhook(b"b", str(time.time()), "\u00e9\u00e9",
                                 "s3cret")
        self.assertEqual(verdict["reason"], "signature mismatch")
        self.assertTrue(token_matches("abc", {"abc", "def"}))
        self.assertFalse(token_matches("abd", {"abc", "def"}))
        self.assertFalse(token_matches(None, {"abc"}))

    def test_webhook_subscribers_are_http_endpoints(self):
        from webhooks import WebhookRegistry
        registry = WebhookRegistry(os.path.join(self.root, "hooks.json"))
        with open(os.path.join(self.root, "secret.txt"), "w") as f:
            f.write("local file")
        with self.assertRaises(ValueError):
            registry.register(f"file://{self.root}/secret.txt")
        registry.subscribers.append({"url": f"file://{self.root}/secret.txt",
                                     "event_types": ["*"]})
        dead = registry.notify("run.finished", {"answer": "x"},
                               max_retries=1, backoff_s=0)
        self.assertEqual(len(dead), 1)
        self.assertIn("not http", dead[0]["error"])


# --- the garbage collector --------------------------------------------------

def cli(*argv):
    """The operator CLI, in process: (exit code, parsed --json payload)."""
    import contextlib
    import io
    from harness_cli import main
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(["--json", *argv])
    text = out.getvalue().strip()
    return code, (json.loads(text) if text else None)


class TestGarbageCollector(Scratch):
    def setUp(self):
        super().setUp()
        self.registry = Registry(self.runs)
        self.registry.register("policy", "kept-policy",
                               {"rules": [], "vectors": [
                                   {"intent": {"kind": "write_file",
                                               "path": "p",
                                               "content": "x"},
                                    "expect": "default"}]}, "prep")
        # genuinely different content per name: identical content shares
        # one artifact id and aliases the names
        self.registry.register("dataset", "orphan-ds",
                               {"rows": [{"x": [0.6], "y": 1.1}]}, "prep")

    def test_a_committed_sweep_moves_the_artifact_and_the_ledger_verifies(self):
        """A committed sweep used to move nothing: the names went into the
        trash ledger and every artifact stayed in the registry — under a
        record type the journal validator rejects, so the trash journal
        never verified either."""
        from collector import gc_plan, restore, sweep, trash_entries
        artifact_id = self.registry.by_name("orphan-ds")["artifact_id"]
        plan = gc_plan(self.registry)
        self.assertEqual(plan["collect"], ["orphan-ds"])
        result = sweep(self.registry, plan, self.runs, commit=True)
        self.assertEqual(result["moved"], ["orphan-ds"])
        self.assertIsNone(self.registry.by_name("orphan-ds"))
        self.assertIsNotNone(self.registry.by_name("kept-policy"))
        stored = os.path.join(self.runs, "trash",
                              artifact_id.replace(":", "_") + ".json")
        with open(stored) as f:
            self.assertEqual(json.load(f)["rows"], [{"x": [0.6], "y": 1.1}])
        journal = os.path.join(self.runs, "trash", "trash.journal.jsonl")
        Ledger.verify_file(journal)  # it used to carry an unknown type
        self.assertEqual([r["type"] for r in load(journal)],
                         ["artifact.trashed"])
        self.assertEqual(list(trash_entries(self.runs)), ["orphan-ds"])
        # recoverable: the content comes back, and that is a record too
        restore(self.registry, self.runs, "orphan-ds")
        self.assertEqual(self.registry.by_name("orphan-ds")["content"],
                         {"rows": [{"x": [0.6], "y": 1.1}]})
        self.assertFalse(os.path.exists(stored))
        self.assertEqual([r["type"] for r in load(journal)],
                         ["artifact.trashed", "artifact.restored"])
        self.assertEqual(trash_entries(self.runs), {})
        Ledger.verify_file(journal)

    def test_an_artifact_a_surviving_name_aliases_is_never_moved(self):
        """Content addressing: two names, one stored artifact."""
        from collector import gc_plan, sweep
        self.registry.register("dataset", "kept-ds",
                               {"rows": [{"x": [0.6], "y": 1.1}]}, "prep")
        self.registry.register("dataset", "alias-ds",
                               {"rows": [{"x": [0.6], "y": 1.1}]}, "prep")
        # every alias resolves to ITS OWN name (they used to all answer
        # with whichever name was published last)
        self.assertEqual({self.registry.by_name(n)["name"]
                          for n in ("kept-ds", "alias-ds", "orphan-ds")},
                         {"kept-ds", "alias-ds", "orphan-ds"})
        self.assertEqual(sorted(a["name"] for a in
                                self.registry.all_artifacts()
                                if a["kind"] == "dataset"),
                         ["alias-ds", "kept-ds", "orphan-ds"])
        plan = gc_plan(self.registry, pins=["kept-ds"])
        self.assertIn("alias-ds", plan["collect"])
        result = sweep(self.registry, plan, self.runs, commit=True)
        self.assertEqual(result["moved"], [])
        self.assertIn("alias-ds", result["skipped"])
        self.assertIsNotNone(self.registry.by_name("kept-ds"))
        self.assertIsNotNone(self.registry.by_name("alias-ds"))

    def test_the_operator_can_list_the_trash_and_restore_from_it(self):
        code, payload = cli("--root", self.root, "gc", "--commit")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["moved"], ["orphan-ds"])
        code, payload = cli("--root", self.root, "gc", "--trash")
        self.assertEqual([entry["name"] for entry in payload["trash"]],
                         ["orphan-ds"])
        code, payload = cli("--root", self.root, "gc", "--restore",
                            "orphan-ds")
        self.assertEqual(code, 0, payload)
        self.assertIsNotNone(self.registry.by_name("orphan-ds"))
        code, payload = cli("--root", self.root, "gc", "--restore",
                            "orphan-ds")
        self.assertEqual(code, 2)  # no longer in the trash
        self.assertIn("is not in the trash", payload["error"])


# --- the always-on loop, federation, plugins -----------------------------

class TestWatchLoop(Scratch):
    def test_a_failing_phase_never_stops_the_tick(self):
        """One raising phase used to end the tick for everything behind
        it — and in run_forever, the loop itself: a daemon thread that
        died without a record."""
        from watch import WatchLoop
        mgr = RunManager(self.runs, max_workers=1)
        loop = WatchLoop(self.runs, manager=mgr)

        def explode(now_ms):
            raise RuntimeError("cron library on fire")

        loop.schedules.tick = explode
        mgr.submit(RunSpec(goal="g", run_id="queued", capabilities={},
                           steps=[final("ran anyway")], clock=clock()))
        failed = loop.tick(now_ms=BASE_MS)
        self.assertEqual([f["phase"] for f in failed], ["schedules"])
        # the drain behind it still ran
        self.assertEqual(
            typed(journal_of(self.runs, "queued"), RUN_FINISHED)[-1][
                "payload"]["answer"], "ran anyway")
        sysj = load(os.path.join(self.runs, "system.journal.jsonl"))
        errors = [r["payload"] for r in sysj
                  if r["type"] == "watch.error"]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["phase"], "schedules")
        self.assertIn("cron library on fire", errors[0]["error"])
        self.assertEqual(len(loop.errors), 1)

    def test_a_retention_failure_is_journaled_not_swallowed(self):
        from watch import WatchLoop
        mgr = RunManager(self.runs, max_workers=1)
        loop = WatchLoop(self.runs, manager=mgr, maintenance_every=1)
        with mock.patch("retention.apply_retention",
                        side_effect=RuntimeError("trash dir is read-only")):
            failed = loop.tick(now_ms=BASE_MS)
        self.assertEqual([f["phase"] for f in failed], ["retention"])
        self.assertIsNone(loop.last_retention)
        sysj = load(os.path.join(self.runs, "system.journal.jsonl"))
        self.assertIn("read-only", json.dumps(sysj))


class TestFederationSigning(Scratch):
    """The publisher computes the checksum over its own content: that
    proves integrity, not who sent it."""
    KEY = "federation-shared-secret"

    def fed(self, name, key):
        from federation import Federation
        return Federation(os.path.join(self.root, name),
                          os.path.join(self.root, "gossip"), name,
                          signing_key=key)

    def test_a_keyed_node_refuses_unsigned_and_forged_arrivals(self):
        node_a = self.fed("node-a", self.KEY)
        node_b = self.fed("node-b", self.KEY)
        node_a.publish_fact({"claim_id": "sha256:" + "1" * 64,
                             "note": "a"})
        registry = Registry(os.path.join(self.root, "node-b"))
        self.assertEqual(node_b.import_facts(registry), 1)
        # an arrival from a node that does not hold the key: intact, and
        # refused on a keyed node — with the refusal on the record
        unsigned = "sha256:" + "2" * 64
        self.fed("node-c", None).publish_fact({"claim_id": unsigned,
                                               "note": "c"})
        self.assertEqual(node_b.import_facts(registry), 0)
        self.assertIn("signature", node_b.last_refusals[0]["reason"])
        self.assertIsNotNone(registry.rejection_for_claim(
            "import:fact:" + unsigned[:24]))
        # a signed arrival with its content swapped underneath
        signed = "sha256:" + "3" * 64
        self.fed("node-d", self.KEY).publish_fact({"claim_id": signed,
                                                   "note": "d"})
        forged_path = os.path.join(
            self.root, "gossip", "node-d",
            "fact-" + signed.replace(":", "-")[:48] + ".json")
        with open(forged_path) as f:
            forged = json.load(f)
        forged["content"]["note"] = "swapped"
        with open(forged_path, "w") as f:
            json.dump(forged, f)
        self.assertEqual(node_b.import_facts(registry), 0)
        self.assertIn("signature", node_b.last_refusals[0]["reason"])

    def test_an_unkeyed_node_keeps_the_checksum_only_gossip(self):
        self.fed("node-c", None).publish_fact(
            {"claim_id": "sha256:" + "4" * 64, "note": "c"})
        registry = Registry(os.path.join(self.root, "node-e"))
        self.assertEqual(self.fed("node-e", None).import_facts(registry), 1)


class TestPlugins(unittest.TestCase):
    def test_plugins_load_only_when_acknowledged_and_never_silently(self):
        """A plugin is arbitrary code in this process. Loading used to be
        unacknowledged, and a plugin that failed to load vanished without
        a trace."""
        from plugins import PluginManager
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pdir = os.path.join(tmp.name, "plugins")
        os.makedirs(pdir)
        with open(os.path.join(pdir, "good.py"), "w") as f:
            f.write("def register(api):\n"
                    "    api.add_verifier('v', lambda *a, **k: {})\n")
        with open(os.path.join(pdir, "bad.py"), "w") as f:
            f.write("def register(api):\n    raise RuntimeError('broken')\n")
        unacknowledged = PluginManager(pdir)
        self.assertEqual(unacknowledged.load_all(), [])
        self.assertEqual(set(unacknowledged.load_errors), {"good", "bad"})
        self.assertIn("arbitrary Python",
                      unacknowledged.load_errors["good"])
        with self.assertRaises(PermissionError):
            unacknowledged.load("good")
        acknowledged = PluginManager(pdir, trust_plugins=True)
        self.assertEqual(acknowledged.load_all(), ["good"])
        self.assertIn("broken", acknowledged.load_errors["bad"])


# --- fixes where two modules meet -------------------------------------------

class TestIntegratedFindings(Scratch):
    def test_skill_verification_is_not_circular(self):
        """The verifier ran a skill under the skill's OWN declared
        capabilities: a skill declaring `echo` proved itself."""
        registry = Registry(self.runs)

        def skill(name, steps, caps):
            registry.register("skill", name, {
                "steps": steps, "required_capabilities": caps, "params": []},
                "trainer")

        skill("self-approved", [echo_step("verified"), final("ran")],
              {"allow_commands": ["echo"], "allow_read_paths": [],
               "allow_domains": []})
        skill("plain", [write_step("out.txt"), final("wrote")],
              {"allow_commands": [], "allow_read_paths": [],
               "allow_domains": []})
        report = auto.auto_verify_skill(registry, "self-approved", self.runs)
        self.assertFalse(report["verified"])
        self.assertTrue(report["had_denial"])
        self.assertTrue(report["reason"])
        self.assertFalse(registry.by_name("skill-verify:self-approved")
                         ["content"]["verified"])
        # the verifier's own grant is what lets the step through
        report = auto.auto_verify_skill(
            registry, "self-approved", self.runs,
            capabilities={"allow_commands": ["echo"]})
        self.assertTrue(report["verified"])
        # a skill needing nothing beyond the workspace verifies unaided
        report = auto.auto_verify_skill(registry, "plain", self.runs)
        self.assertTrue(report["verified"])

    def test_the_learning_loop_publishes_signatures_when_the_node_holds_the_key(self):
        """A keyed node published unsigned artifacts — exactly what every
        peer holding the same key refuses: the loop ran, nothing moved.
        (The code before the review had no federation signing at all, so
        this pins the two halves staying joined, not an old defect.)"""
        from fleet import _gossip_cycle
        key = "federation-shared-secret"
        gossip = os.path.join(self.root, "gossip")
        runs_a, runs_b = (os.path.join(self.root, n) for n in ("a", "b"))
        reg_a = Registry(runs_a, signing_key=key)
        reg_b = Registry(runs_b, signing_key=key)
        reg_a.register("fact", "finding",
                       {"claim_id": "sha256:" + "5" * 64, "note": "a"}, "prep")
        summary = _gossip_cycle(runs_a, reg_a, gossip, "node-a")
        self.assertEqual(summary["published_facts"], 1)
        summary_b = _gossip_cycle(runs_b, reg_b, gossip, "node-b")
        self.assertEqual(summary_b["imported_facts"], 1)
        self.assertEqual(summary_b["refusals"], [])

    def test_cli_receipt_and_story_survive_compaction(self):
        """The CLI read the journal file line by line: after a compaction
        the early records had left the story, and the seal never saw the
        archives."""
        cli("--root", self.root, "init")
        runs = os.path.join(self.root, "runs")
        mgr = RunManager(runs)
        submit(mgr, "compacted", "greet", {"allow_commands": ["echo"]},
               [echo_step("early"), write_step("later.txt"), final("done")])
        before = cli("--root", self.root, "receipt", "compacted")
        self.assertEqual(before[0], 0)
        self.assertEqual(before[1]["refusals"], [])
        self.assertEqual(len(before[1]["actions"]), 2)
        journal = os.path.join(runs, "compacted", "journal.jsonl")
        compact_journal(journal, keep_tail=1)
        self.assertLess(len(journal_of(runs, "compacted")), 4)
        after = cli("--root", self.root, "receipt", "compacted")
        self.assertEqual(after[0], 0)
        self.assertEqual(after[1]["actions"], before[1]["actions"])
        self.assertEqual(after[1]["outcome"], "done")
        self.assertTrue(after[1]["seal"].startswith("verified"),
                        after[1]["seal"])
        code, story = cli("--root", self.root, "story", "compacted")
        self.assertEqual(code, 0)
        self.assertTrue(any("early" in line for line in story["story"]),
                        story)
        # and a broken archive stops the receipt, naming it — a seal over
        # half the history would read as a clean bill of health
        archives = [n for n in os.listdir(os.path.join(runs, "compacted"))
                    if ".archive-" in n]
        self.assertTrue(archives)
        broken = os.path.join(runs, "compacted", archives[0])
        with open(broken, "rb") as f:
            kept = f.read()
        with open(broken, "ab") as f:
            f.write(b'{"hash":"x"}\n')
        code, payload = cli("--root", self.root, "receipt", "compacted")
        self.assertEqual(code, 1)
        self.assertIn(archives[0], payload["error"])
        with open(broken, "wb") as f:
            f.write(kept)


    def test_external_attestation_verifier_locates_leaves_in_a_compacted_history(self):
        """The external verifier located a record's leaf by its seq. In a
        compacted journal's attested history the live tail restarts its
        seq numbers, so every tail record verified as absent."""
        import importlib.util
        from merkle import attest, inclusion_proof
        path = os.path.join(self.root, "books.journal.jsonl")
        os.makedirs(self.root, exist_ok=True)
        ledger = Ledger(path, clock=clock())
        ledger.open()
        for i in range(6):
            ledger.append("model.turn", {"run_id": "r", "index": i})
        ledger.close()
        compact_journal(path, keep_tail=2)
        att = attest(path, Registry(self.runs), signer_key="auditor-key")
        # the tail keeps two records plus the snapshot that carries the
        # rest: three of the six ride in the archive
        self.assertEqual(att["manifest"]["coverage"]["archived_records"], 3)
        history = read_history(path)
        self.assertEqual(len(history), 6)
        self.assertNotEqual(history[-1]["seq"], 5)  # the tail restarts
        spec = importlib.util.spec_from_file_location(
            "verify_attestation",
            os.path.join(REPO, "tools", "verify_attestation.py"))
        external = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(external)
        for position in (0, 3, 5):
            proof = inclusion_proof(history, position)
            ok, reason = external.verify(att["signed_manifest"],
                                         history[position], proof,
                                         "auditor-key")
            self.assertTrue(ok, f"position {position}: {reason}")
        # the proof must be this record's, at a position inside its block
        ok, reason = external.verify(att["signed_manifest"], history[2],
                                     inclusion_proof(history, 0),
                                     "auditor-key")
        self.assertFalse(ok)
        self.assertIn("another record", reason)
        forged = dict(inclusion_proof(history, 5), position=10 ** 6)
        self.assertFalse(external.verify(att["signed_manifest"], history[5],
                                         forged, "auditor-key")[0])
        # and a malformed document is a rejection, not a stack trace
        self.assertFalse(external.verify({}, history[5], {"siblings": []})[0])

    def test_a_trigger_born_before_a_compaction_still_fires_after_it(self):
        """A trigger's birth was anchored by the system journal's seq. An
        offline compaction restarts the numbering, so a trigger born at
        seq N stayed silent until the new seq passed N."""
        from triggers import TriggerRegistry
        runs = os.path.join(self.root, "runs")
        os.makedirs(runs)
        sysj = os.path.join(runs, "system.journal.jsonl")
        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        for i in range(12):
            kind = "sched.completed" if i == 2 else "run.started"
            ledger.append(kind, {"run_id": f"r{i}"})
        ledger.close()
        trig = TriggerRegistry(runs)
        trig.create("journal", {"record_type": "sched.completed"},
                    {"event": "tick"}, trigger_id="t-1")
        # born with the journal at r11: r2 predates it, r13 does not
        self.assertEqual(trig.list()["t-1"]["created_at_seq"], 11)
        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        ledger.append("run.started", {"run_id": "r12"})
        ledger.append("sched.completed", {"run_id": "r13"})
        ledger.close()
        fired = TriggerRegistry(runs).check_journal(load(sysj))
        self.assertEqual([f["params"]["seq"] for f in fired], [13])
        compact_journal(sysj, keep_tail=3)
        self.assertEqual([r["payload"].get("run_id") for r in load(sysj)],
                         [None, "r11", "r12", "r13"])
        self.assertLess(load(sysj)[-1]["seq"], 11)  # numbering restarted
        # the restarted cursor re-scans the tail: r11 (the birth record
        # itself) stays silent, and r13 is not fired twice
        self.assertEqual(TriggerRegistry(runs).check_journal(load(sysj)), [])
        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        rec = ledger.append("sched.completed", {"run_id": "late"})
        ledger.close()
        self.assertLess(rec["seq"], 11)
        fired = TriggerRegistry(runs).check_journal(load(sysj))
        self.assertEqual([f["ref"] for f in fired],
                         [f"seq-{rec['seq']}-{rec['hash'][:12]}"])

    def test_a_firing_never_repeats_because_the_journal_was_compacted(self):
        """Firings were deduplicated by `seq-hash` — and compaction
        rewrites both for every record it keeps, then re-scans them: the
        same record fired its trigger a second time."""
        from triggers import TriggerRegistry
        runs = os.path.join(self.root, "runs")
        os.makedirs(runs)
        sysj = os.path.join(runs, "system.journal.jsonl")
        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        for i in range(4):
            ledger.append("run.started", {"run_id": f"r{i}"})
        ledger.close()
        trig = TriggerRegistry(runs)
        trig.create("journal", {"record_type": "sched.completed"},
                    {"goal": "react"}, trigger_id="t-1")
        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        ledger.append("sched.completed", {"run_id": "done-1"})
        ledger.close()
        fired = TriggerRegistry(runs).check_journal(load(sysj))
        self.assertEqual(len(fired), 1)
        runs_before = set(os.listdir(runs))
        compact_journal(sysj, keep_tail=3)
        tail = load(sysj)[1:]
        self.assertEqual([r["payload"]["run_id"] for r in tail],
                         ["r2", "r3", "done-1"])
        self.assertNotEqual(fired[0]["ref"],
                            f"seq-{tail[-1]['seq']}-{tail[-1]['hash'][:12]}")
        # the kept record comes back with a new seq and hash: not new
        self.assertEqual(TriggerRegistry(runs).check_journal(load(sysj)), [])
        self.assertEqual(set(os.listdir(runs)) - runs_before,
                         {"system.journal.jsonl.archive-1.jsonl"})

    def test_a_firing_recorded_before_keys_existed_does_not_repeat_either(self):
        """An older version named a firing only by its pre-compaction
        hash; the last scan's timestamp is what then marks the tail as
        seen."""
        from triggers import TriggerRegistry
        runs = os.path.join(self.root, "runs")
        os.makedirs(runs)
        sysj = os.path.join(runs, "system.journal.jsonl")

        class OldStyle(TriggerRegistry):
            def fire(self, trigger_id, ref, params=None, key=None):
                return super().fire(trigger_id, ref, params, key=None)

        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        for i in range(4):
            ledger.append("run.started", {"run_id": f"r{i}"})
        ledger.close()
        trig = OldStyle(runs)
        trig.create("journal", {"record_type": "sched.completed"},
                    {"event": "tick"}, trigger_id="t-1")
        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        ledger.append("sched.completed", {"run_id": "done-1"})
        ledger.close()
        self.assertEqual(len(OldStyle(runs).check_journal(load(sysj))), 1)
        compact_journal(sysj, keep_tail=3)
        self.assertEqual(TriggerRegistry(runs).check_journal(load(sysj)), [])
        # and what arrives after the compaction is still new work
        ledger = Ledger(sysj, clock=clock())
        ledger.open()
        ledger.append("sched.completed", {"run_id": "done-2"})
        ledger.close()
        fired = TriggerRegistry(runs).check_journal(load(sysj))
        self.assertEqual([f["params"]["seq"] for f in fired],
                         [len(load(sysj)) - 1])

    def test_a_dispatch_queue_entry_cannot_carry_a_path(self):
        """A job id read back from the queue was used as a file name
        (results/<id>.result.json) and as a run id: an entry naming a
        path wrote and ran outside its directories."""
        from dispatch import Dispatcher
        from fleet import PeerWorker
        queue = os.path.join(self.root, "dispatch")
        d = Dispatcher(queue)
        with self.assertRaises(ValueError):
            d.submit("../outside", {"goal": "g"})
        with open(os.path.join(queue, "pending", "forged.json"), "w") as f:
            json.dump({"job_id": "../../escaped",
                       "spec": {"goal": "g", "steps": []}}, f)
        runs = os.path.join(self.root, "runs")
        RunManager(runs, max_workers=1)
        result = PeerWorker(self.root, runs, name="peer").work_one()
        self.assertEqual(result["outcome"], "refused")
        self.assertFalse(os.path.exists(os.path.join(self.root,
                                                     "escaped.result.json")))
        self.assertFalse(any(name.startswith("dispatched-..")
                             for name in os.listdir(runs)))
        # refused on the record, receipted under the id that was sent,
        # and never handed to another worker
        self.assertEqual(Dispatcher(queue).poll_result("../../escaped"),
                         result)
        self.assertEqual(Dispatcher(queue).requeue_stale(max_age_s=0), 0)

    def test_a_torn_claim_returns_its_job_once_its_taker_is_old_enough(self):
        """A worker that died between taking the exclusive claim and
        writing it left a torn claim that nothing would ever requeue —
        and a claim with no timestamp was requeued at once, live worker
        or not."""
        from dispatch import Dispatcher
        queue = os.path.join(self.root, "dispatch")
        d = Dispatcher(queue)
        d.submit("torn", {"goal": "g"})
        torn = os.path.join(queue, "claimed", "torn.json")
        open(torn, "w").close()  # the crash: claimed, never stamped
        self.assertEqual(d.requeue_stale(), 0)  # the taker may be alive
        old = time.time() - 3600
        os.utime(torn, (old, old))
        self.assertEqual(d.requeue_stale(), 1)
        self.assertEqual(load(os.path.join(queue, "pending", "torn.json"))
                         [0]["job_id"], "torn")
        # a torn claim whose pending copy is gone has lost its spec:
        # that one is left for an operator
        lost = os.path.join(queue, "claimed", "lost.json")
        open(lost, "w").close()
        os.utime(lost, (old, old))
        self.assertEqual(d.requeue_stale(), 0)
        self.assertTrue(os.path.exists(lost))
        # a claim from an older version carries no timestamp: its file's
        # age is the witness, not "stale at once"
        legacy = os.path.join(queue, "claimed", "legacy.json")
        with open(legacy, "w") as f:
            json.dump({"job_id": "legacy", "spec": {"goal": "g"}}, f)
        self.assertEqual(d.requeue_stale(), 0)
        os.utime(legacy, (old, old))
        self.assertEqual(d.requeue_stale(), 1)
        self.assertEqual(load(os.path.join(queue, "pending", "legacy.json"))
                         [0]["job_id"], "legacy")

    def test_a_backup_manifest_cannot_name_a_path_outside_the_backup(self):
        """Restore joined each manifest entry straight onto its
        directories: an entry like `../x` was read — and written —
        outside the backup and the staging copy."""
        from backup import restore_namespace
        source = os.path.join(self.root, "source")
        os.makedirs(os.path.join(source, "runs"))
        with open(os.path.join(source, "runs", "journal.jsonl"), "w") as f:
            f.write("one record\n")
        backup_dir = os.path.join(self.root, "backups")
        os.makedirs(backup_dir)
        from backup import backup_namespace
        report = backup_namespace(source, backup_dir)
        manifest_path = os.path.join(report["backup_dir"], "MANIFEST.json")
        with open(manifest_path) as f:
            manifest = json.load(f)
        secret = os.path.join(self.root, "outside.txt")
        with open(secret, "w") as f:
            f.write("outside the backup\n")
        entry = dict(manifest["files"][0])
        entry["path"] = "../outside.txt"
        entry["sha256"] = hashlib.sha256(
            b"outside the backup\n").hexdigest()
        manifest["files"].append(entry)
        with open(manifest_path, "w") as f:
            json.dump(manifest, f)
        dest = os.path.join(self.root, "live")
        with self.assertRaises(ValueError):
            restore_namespace(report["backup_dir"], dest)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(
            [n for n in os.listdir(self.root) if "restore-staging" in n],
            [])


# --- the bare-metal kernel ---------------------------------------------------

def _tool(name):
    """A module from tools/ by path (the directory is not a package)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(REPO, "tools", name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cargo():
    import shutil
    return shutil.which("cargo") or next(
        (os.path.expanduser(p) for p in ("~/.cargo/bin/cargo",
                                         "~/.cargo/bin/cargo.exe")
         if os.path.exists(os.path.expanduser(p))), None)


class TestMetalKernel(unittest.TestCase):
    """The kernel's journal is decided by tools/oracle.py on the dev rig
    (QEMU). These run anywhere, against the metal logs committed with
    the repository.

    Four of the five pass on the pre-review code as well: they pin
    committed evidence and prove the checker can fail, which is their
    job. The kernel defect itself is pinned by the host contract test
    (the pre-review writer panics) and, on the rig, by the oracle."""

    def metal_log(self, name):
        return _tool("oracle").journal_lines(
            os.path.join(REPO, "metal", name))

    def test_committed_run_logs_are_the_real_loops_decisions(self):
        """A metal journal's decisions are replayed through the real
        Agent loop: same admissions, denials, reasons, same order.
        (An evidence check: it passes on the pre-review code too — the
        loop made the same decisions there.)"""
        oracle = _tool("oracle")
        for name in ("day57-drive.log", "live-agent-rehearsal.log"):
            problems = oracle.anchor_to_agent_loop(
                self.metal_log(name))
            self.assertEqual(problems, [], name)

    def test_the_live_log_the_kernel_called_verified_holds_a_broken_record(self):
        """Committed evidence: metal/live-metal-session.log ends in a
        run.finished record that is NOT JSON (its answer was cut off at
        a non-ASCII character) — and the console above it says "chain
        verified on metal" and "DAYS 5-7: PASS". The old string writer
        stopped mid-string; the checker must say so. (An evidence
        check: it passes on the pre-review code too; what it pins is
        the committed log and the checker, not a Python fix.)"""
        problems = _tool("oracle").anchor_to_agent_loop(
            self.metal_log("live-metal-session.log"))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("record 10 is not JSON", problems[0])

    def test_the_anchor_can_fail(self):
        """The checker is not a rubber stamp: a record edited after the
        fact breaks the chain, and an honestly-chained journal that
        admits what the real loop denies is called out. (Passes on the
        pre-review code too.)"""
        oracle = _tool("oracle")
        lines = self.metal_log("day57-drive.log")
        self.assertEqual(oracle.anchor_to_agent_loop(lines), [])
        # a record edited after the fact no longer chains
        for i, line in enumerate(lines):
            record = json.loads(line)
            if record["type"] == "intent.denied":
                record["payload"]["reason"] = \
                    "program 'curl' in allow_commands"
                lines[i] = json.dumps(record, sort_keys=True,
                                      separators=(",", ":"))
                break
        problems = oracle.anchor_to_agent_loop(lines)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("do not chain", problems[0])
        # and an honestly-chained journal that ADMITS what the real
        # loop denies: the chain is fine, the decision is not
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "j.jsonl")
            led = Ledger(path, clock=clock()).open()
            run = {"run_id": "metal"}
            led.append(RUN_STARTED, {"capabilities": {}, "goal":
                                     oracle.GOAL, **run})
            led.append(INTENT_PROPOSED, {
                "intent": {"argv": ["curl", "evil.example/x"],
                           "kind": "run_command"},
                "intent_id": "intent-1", **run})
            led.append(INTENT_ADMITTED, {
                "capability": "command:curl", "intent_id": "intent-1",
                "reason": "program 'curl' in allow_commands", **run})
            led.append(EFFECT_EXECUTED, {
                "intent_id": "intent-1",
                "receipt": {"bytes": 20, "kind": "write_console"}, **run})
            led.append(RUN_FINISHED, {"answer": "done", **run})
            led.close()
            with open(path) as f:
                forged = [line.rstrip("\n") for line in f if line.strip()]
        problems = oracle.anchor_to_agent_loop(forged)
        self.assertTrue(problems)
        self.assertTrue(any("reason: metal says" in p for p in problems),
                        problems)

    def test_the_oracle_mirror_is_the_real_loop(self):
        """The byte-diff mirror hand-writes the record sequence; the
        anchor keeps it honest: mirror_journal's decisions are the real
        loop's. (An evidence check: it passes on the pre-review code
        too.)"""
        import tempfile
        oracle = _tool("oracle")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mirror.jsonl")
            lines = oracle.mirror_journal(path)
        self.assertEqual(len(lines), 1 + 3 + 2 + 2 + 2 + 2 + 3 + 1)
        self.assertEqual(oracle.anchor_to_agent_loop(lines), [])

    @unittest.skipUnless(_cargo(), "no cargo on this host")
    def test_the_kernels_writer_and_path_decision_are_pythons(self):
        """The kernel's own journal.rs and monitor.rs, compiled for this
        host, write the bytes the Python ledger writes (non-ASCII and
        control characters included), refuse what does not fit instead
        of panicking (the old writer: `range end index 1025 out of
        range`), and give every path decision Python gives."""
        import tempfile
        contract = _tool("host_contract")
        with tempfile.TemporaryDirectory() as tmp:
            report = contract.run(_cargo(), target_dir=tmp)
        self.assertTrue(report["built"], report["mismatches"])
        self.assertEqual(report["mismatches"], [])
        self.assertEqual(report["chain_error"], "")
        self.assertGreater(report["refused"], 0)
        self.assertEqual(report["checked"],
                         report["records"] + report["paths"])


if __name__ == "__main__":
    unittest.main()
