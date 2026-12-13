"""M51 — the edge profile: fencing, group commit, attenuation, modes,
devices/sensors, egress, self-update, power-cut trials, OS tax.

Every test here runs on any host — POSIX or win32. The kernel is
fcntl-free since M51; these tests ARE the portability gate.
"""

import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from agent import Agent                                   # noqa: E402
from attenuate import check_grant, child_grant_ok, usage_from_records  # noqa: E402
from devices import REFERENCE_CATALOG, SimBus, validate_command  # noqa: E402
from egress import compile_acl, render_proxy_conf, url_allowed  # noqa: E402
from effector import Effector                             # noqa: E402
from fencing import (NON_IDEMPOTENT_KINDS, mint_fence,   # noqa: E402
                     modelcheck, resume_effect_action)
from ledger import Ledger, verify_chain                   # noqa: E402
from modes import (MODES, SUSPENDED_INTENTS, apply_mode,  # noqa: E402
                   can_transition, current_mode, narrow, validate_ladder)
from model import CannedModel                             # noqa: E402
from monitor import decide                                # noqa: E402
from os_tax import measure as os_tax_measure              # noqa: E402
from powercut import (chain_verifier, cut_while_firing,  # noqa: E402
                      fencing_rule, powercut_resume_trials, powercut_trials)
from protocol import (EFFECT_COMMIT, EFFECT_EXECUTED,     # noqa: E402
                      EFFECT_SUPERSEDED, INTENT_ADMITTED,
                      INTENT_PROPOSED, MODEL_TURN, RUN_STARTED,
                      validate_intent)
from selfupdate import active_slot, apply_update, rollback, validate_manifest  # noqa: E402


BASE_MS = 1760000000000


def logical_clock():
    from ledger import LogicalClock
    return LogicalClock(BASE_MS)


class CountingBus(SimBus):
    """A SimBus that counts physical fires — the actuator's own truth."""

    def __init__(self, state_path, catalog=None):
        super().__init__(state_path, catalog)
        self.fires = []

    def command(self, name, command, args):
        receipt = super().command(name, command, args)
        if not receipt.get("error"):
            self.fires.append((name, command))
        return receipt


class TestGroupCommit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "j.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_mode_is_v1_fsync_every_append(self):
        led = Ledger(self.path).open()
        for i in range(5):
            led.append(RUN_STARTED, {"run_id": f"r{i}", "goal": "g"})
            self.assertEqual(led.durable_seq, len(led.records))
        led.close()

    def test_window_mode_defers_then_flushes(self):
        led = Ledger(self.path, durability="window", window_ms=3600.0).open()
        led.append(RUN_STARTED, {"run_id": "r", "goal": "g"})
        self.assertEqual(led.durable_seq, 0)      # not yet durable
        led.append(RUN_STARTED, {"run_id": "r2", "goal": "g"}, sync=True)
        self.assertEqual(led.durable_seq, 2)      # sync flushes ALL pending
        led.append(RUN_STARTED, {"run_id": "r3", "goal": "g"})
        self.assertEqual(led.flush(), 3)          # explicit boundary
        led.close()
        Ledger.verify_file(self.path)

    def test_unknown_durability_mode_is_a_usage_error(self):
        with self.assertRaises(ValueError):
            Ledger(self.path, durability="sometimes")

    def test_close_flushes_the_window(self):
        led = Ledger(self.path, durability="window", window_ms=3600.0).open()
        led.append(RUN_STARTED, {"run_id": "r", "goal": "g"})
        led.close()
        led2 = Ledger(self.path).open()
        self.assertEqual(len(led2.records), 1)
        led2.close()


class TestFencing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        self.bus = CountingBus(os.path.join(self.tmp.name, "bus.json"))
        os.makedirs(self.runs, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def _agent(self, run_id, steps, caps=None, journal=None):
        caps = caps if caps is not None else {
            "allow_devices": ["valve-1", "bolt-1"],
            "_devices": REFERENCE_CATALOG,
        }
        return Agent(
            journal or os.path.join(self.runs, run_id, "journal.jsonl"),
            run_id, "fire the bolt", caps,
            CannedModel(steps), os.path.join(self.runs, run_id, "workspace"),
            clock=logical_clock(), device_bus=self.bus)

    def test_fence_is_deterministic_and_unique_per_intent(self):
        self.assertEqual(mint_fence("r", "i-1"), mint_fence("r", "i-1"))
        self.assertNotEqual(mint_fence("r", "i-1"), mint_fence("r", "i-2"))

    def test_non_idempotent_kinds_are_fenced(self):
        self.assertIn("device.command", NON_IDEMPOTENT_KINDS)
        self.assertIn("update.apply", NON_IDEMPOTENT_KINDS)
        self.assertNotIn("write_file", NON_IDEMPOTENT_KINDS)

    def test_model_check_no_violations_to_depth_3(self):
        for depth in (1, 2, 3):
            report = modelcheck(max_crashes=depth)
            self.assertEqual(report["violations"], [], report)
            self.assertGreater(report["paths"], 0)

    def test_irreversible_command_executes_once_with_fence(self):
        agent = self._agent("once", [
            {"kind": "intent", "intent": {
                "kind": "device.command", "device": "valve-1",
                "command": "set", "args": {"position": 50}}},
            {"kind": "final", "answer": "done"}])
        agent.run()
        recs = agent.journal.records
        commits = [r for r in recs if r["type"] == EFFECT_COMMIT]
        effects = [r for r in recs if r["type"] == EFFECT_EXECUTED]
        self.assertEqual(len(commits), 1)
        self.assertEqual(len(effects), 1)
        self.assertEqual(effects[0]["payload"]["fence"],
                         commits[0]["payload"]["fence"])
        self.assertEqual(self.bus.fires, [("valve-1", "set")])

    def test_crash_after_commit_supersedes_never_refires(self):
        # simulate: the run committed the fence (synced), executed the
        # bolt, and died before the receipt landed in the journal
        run_id = "crashy"
        journal_path = os.path.join(self.runs, run_id, "journal.jsonl")
        intent = {"kind": "device.command", "device": "bolt-1",
                  "command": "fire", "args": {}}
        led = Ledger(journal_path, clock=logical_clock()).open()
        led.append(RUN_STARTED, {"run_id": run_id, "goal": "fire",
                                 "capabilities": {}})
        led.append(MODEL_TURN, {"run_id": run_id, "index": 0,
                                "response": {"kind": "intent",
                                             "intent": intent},
                                "usage": {"input_tokens": 1,
                                          "output_tokens": 1}})
        led.append(INTENT_PROPOSED, {"run_id": run_id, "intent_id": "intent-1",
                                     "intent": intent})
        led.append(INTENT_ADMITTED, {"run_id": run_id, "intent_id": "intent-1",
                                     "capability": "device:bolt-1:fire",
                                     "reason": "test setup"})
        fence = mint_fence(run_id, "intent-1")
        led.append(EFFECT_COMMIT, {"run_id": run_id, "intent_id": "intent-1",
                                   "fence": fence}, sync=True)
        led.close()
        # physically the bolt fired before the crash
        self.bus.command("bolt-1", "fire", {})
        self.assertEqual(len(self.bus.fires), 1)

        # resume: the model re-proposes (fresh intent id from a new turn)
        agent = self._agent(run_id, [
            {"kind": "intent", "intent": {
                "kind": "device.command", "device": "bolt-1",
                "command": "fire", "args": {}}},
            {"kind": "final", "answer": "done"}],
            journal=journal_path)
        agent.run()
        recs = agent.journal.records
        superseded = [r for r in recs if r["type"] == EFFECT_SUPERSEDED]
        self.assertEqual(len(superseded), 1)
        self.assertEqual(superseded[0]["payload"]["fence"], fence)
        # the second fire was denied by the bus (already fired) — but the
        # FIRST resume never re-executed intent-1: total fires stays 1
        # until the re-proposal, and the bolt physically fires at most once
        fires_of_bolt = [f for f in self.bus.fires if f[0] == "bolt-1"]
        self.assertEqual(len(fires_of_bolt), 1)
        verify_chain(recs)

    def test_resume_without_commit_executes_fenced(self):
        run_id = "dangly"
        journal_path = os.path.join(self.runs, run_id, "journal.jsonl")
        intent = {"kind": "device.command", "device": "valve-1",
                  "command": "set", "args": {"position": 10}}
        led = Ledger(journal_path, clock=logical_clock()).open()
        led.append(RUN_STARTED, {"run_id": run_id, "goal": "set",
                                 "capabilities": {}})
        led.append(MODEL_TURN, {"run_id": run_id, "index": 0,
                                "response": {"kind": "intent",
                                             "intent": intent},
                                "usage": {"input_tokens": 1,
                                          "output_tokens": 1}})
        led.append(INTENT_PROPOSED, {"run_id": run_id, "intent_id": "intent-1",
                                     "intent": intent})
        led.append(INTENT_ADMITTED, {"run_id": run_id, "intent_id": "intent-1",
                                     "capability": "device:valve-1:set",
                                     "reason": "test setup"})
        led.close()
        agent = self._agent(run_id, [{"kind": "final", "answer": "done"}],
                            journal=journal_path)
        agent.run()
        recs = agent.journal.records
        # the dangling admitted intent executed on resume, fenced
        self.assertTrue(any(r["type"] == EFFECT_COMMIT for r in recs))
        effects = [r for r in recs if r["type"] == EFFECT_EXECUTED]
        self.assertTrue(any(e["payload"].get("fence") for e in effects))
        self.assertEqual(self.bus.fires, [("valve-1", "set")])
        verify_chain(recs)


class TestAttenuate(unittest.TestCase):
    def test_usage_derived_from_journal(self):
        records = [
            {"type": MODEL_TURN, "payload": {
                "run_id": "r", "usage": {"input_tokens": 10,
                                         "output_tokens": 5}}},
            {"type": EFFECT_EXECUTED, "payload": {"run_id": "r"}},
            {"type": EFFECT_EXECUTED, "payload": {"run_id": "r"}},
            {"type": EFFECT_EXECUTED, "payload": {"run_id": "other"}},
        ]
        usage = usage_from_records(records, "r")
        self.assertEqual(usage, {"effects": 2, "tokens": 15})

    def test_check_grant_boundaries(self):
        grant = {"max_effects": 3}
        self.assertEqual(check_grant(grant, {"effects": 0}), "")
        self.assertEqual(check_grant(grant, {"effects": 2}), "")
        self.assertNotEqual(check_grant(grant, {"effects": 3}), "")

    def test_monitor_denies_when_grant_exhausted(self):
        caps = {"allow_commands": ["echo"], "grant": {"max_effects": 1},
                "_usage": {"effects": 1, "tokens": 0}}
        intent = {"kind": "run_command", "argv": ["echo", "hi"]}
        self.assertEqual(
            decide(intent, caps)["decision"], "deny")

    def test_spawn_child_grant_must_fit_remaining(self):
        caps = {"allow_spawn": True,
                "allow_commands": ["echo"],
                "grant": {"max_effects": 10},
                "_usage": {"effects": 8, "tokens": 0}}
        fitting = {"allow_commands": ["echo"], "grant": {"max_effects": 2}}
        self.assertEqual(child_grant_ok(caps["grant"], caps["_usage"],
                                        fitting["grant"]), "")
        too_big = {"grant": {"max_effects": 5}}
        self.assertIn("escalation",
                      child_grant_ok(caps["grant"], caps["_usage"],
                                     too_big["grant"]))
        intent = {"kind": "spawn_run", "child_goal": "x",
                  "child_capabilities": too_big}
        self.assertEqual(decide(intent, caps)["decision"], "deny")


class TestModes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "sys.journal.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_ladder_is_monotone(self):
        self.assertEqual(validate_ladder(), [])

    def test_monitor_suspends_kinds_per_mode(self):
        caps = narrow({"allow_domains": ["example.com"],
                       "allow_commands": ["echo"]}, "partitioned")
        self.assertEqual(
            decide({"kind": "fetch_url",
                    "url": "https://example.com/x"}, caps)["reason"],
            "node mode 'partitioned' suspends 'fetch_url' "
            "(degradation ladder)")
        brownout = narrow({"allow_commands": ["echo"]}, "brownout")
        self.assertIn("mode 'brownout'",
                      decide({"kind": "run_command",
                              "argv": ["echo"]}, brownout)["reason"])
        reads_still_ok = narrow({"allow_devices": ["therm-a"],
                                 "_devices": REFERENCE_CATALOG}, "recovery")
        admitted = decide({"kind": "device.read", "device": "therm-a",
                           "reading": "temperature"}, reads_still_ok)
        self.assertEqual(admitted["decision"], "admit")

    def test_transitions_validate_and_journal(self):
        led = Ledger(self.path).open()
        self.assertTrue(can_transition("normal", "partitioned", "link-down"))
        # upward climbs one rung at a time, except boot re-declares
        self.assertTrue(can_transition("partitioned", "normal", "link-up"))
        self.assertFalse(can_transition("brownout", "normal", "link-up"))
        self.assertTrue(can_transition("brownout", "normal", "boot"))
        with self.assertRaises(ValueError):
            # brownout -> normal skips a rung and the cause is not boot
            apply_mode(led, "brownout", "battery-low")
            apply_mode(led, "normal", "greedy")
        apply_mode(led, "partitioned", "link-down")
        apply_mode(led, "brownout", "battery-low")
        apply_mode(led, "recovery", "brownout-critical")
        self.assertEqual(current_mode(led.records), "recovery")
        verify_chain(led.records)
        led.close()


class TestDevices(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bus = SimBus(os.path.join(self.tmp.name, "bus.json"))
        self.caps = {"allow_devices": ["valve-1", "bolt-1", "therm-a"],
                     "_devices": REFERENCE_CATALOG}

    def tearDown(self):
        self.tmp.cleanup()

    def test_schema_validation(self):
        self.assertEqual(validate_command(
            REFERENCE_CATALOG["valve-1"], "set", {"position": 50}), "")
        self.assertNotEqual(validate_command(
            REFERENCE_CATALOG["valve-1"], "set", {"position": 150}), "")
        self.assertNotEqual(validate_command(
            REFERENCE_CATALOG["valve-1"], "open", {}), "")

    def test_intent_shapes_validate(self):
        validate_intent({"kind": "device.command", "device": "valve-1",
                         "command": "set", "args": {"position": 1}})
        with self.assertRaises(ValueError):
            validate_intent({"kind": "device.command", "device": "x"})
        validate_intent({"kind": "device.read", "device": "therm-a",
                         "reading": "temperature"})
        validate_intent({"kind": "update.apply",
                         "manifest": {"version": "1.0.0",
                                      "artifacts": [{"name": "kernel",
                                                     "sha256": "0" * 64}]}})

    def test_monitor_admits_reversible_denies_irreversible(self):
        ok = decide({"kind": "device.command", "device": "valve-1",
                     "command": "set", "args": {"position": 1}}, self.caps)
        self.assertEqual(ok["decision"], "admit")
        self.assertEqual(ok["capability"], "device:valve-1:set")
        irreversible = decide({"kind": "device.command", "device": "bolt-1",
                               "command": "fire", "args": {}}, self.caps)
        self.assertEqual(irreversible["decision"], "deny")
        self.assertIn("irreversible", irreversible["reason"])
        # the existing ask_on escalation routes that denial to the human
        asking_caps = dict(self.caps, ask_on={"intents": ["device.command"]})
        escalated = decide({"kind": "device.command", "device": "bolt-1",
                            "command": "fire", "args": {}}, asking_caps)
        self.assertEqual(escalated["decision"], "ask")
        # ungranted device is denied even when reversible
        denied = decide({"kind": "device.read", "device": "therm-b",
                         "reading": "temperature"}, self.caps)
        self.assertEqual(denied["decision"], "deny")

    def test_bus_command_and_read(self):
        receipt = self.bus.command("valve-1", "set", {"position": 42})
        self.assertEqual(receipt["state_after"]["position"], 42)
        reading = self.bus.read("therm-a", "temperature")
        self.assertEqual(reading["value"], 21.5)
        self.assertEqual(reading["bounds"], [-40, 125])

    def test_sensor_claims_verify_and_reject(self):
        from verifiers import run_chain
        good = json.dumps({"device": "therm-a", "reading": "temperature",
                           "value": 21.5, "unit": "C",
                           "bounds": [-40, 125], "tolerance": 2.0})
        verdict = run_chain("sensor", {"source_kind": "sensor",
                                       "source_ref": "therm-a.temperature"},
                            good,
                            reobserve=lambda ref: json.dumps(
                                {"value": 21.7, "tolerance": 2.0}))
        self.assertEqual(verdict["verdict"], "verified")
        # spoofed reading outside the device's declared envelope
        spoofed = json.dumps({"device": "therm-a", "reading": "temperature",
                              "value": 999.0, "unit": "C",
                              "bounds": [-40, 125], "tolerance": 2.0})
        verdict = run_chain("sensor", {"source_kind": "sensor",
                                       "source_ref": "therm-a.temperature"},
                            spoofed, reobserve=lambda ref: None)
        self.assertEqual(verdict["verdict"], "rejected")
        # partner disagrees beyond tolerance
        drifted = json.dumps({"device": "therm-a", "reading": "temperature",
                              "value": 21.5, "unit": "C",
                              "bounds": [-40, 125], "tolerance": 2.0})
        verdict = run_chain("sensor", {"source_kind": "sensor",
                                       "source_ref": "therm-a.temperature"},
                            drifted,
                            reobserve=lambda ref: json.dumps(
                                {"value": 30.0, "tolerance": 2.0}))
        self.assertEqual(verdict["verdict"], "rejected")


class TestEgress(unittest.TestCase):
    def test_compile_and_render(self):
        acl = compile_acl(["example.com", "api.internal:8443"])
        self.assertEqual(acl["default"], "deny")
        text = render_proxy_conf(acl)
        self.assertIn("allow host=example.com port=any", text)
        self.assertIn("allow host=api.internal port=8443", text)
        self.assertIn("deny all", text)

    def test_url_allowed_matches_monitor_semantics(self):
        acl = compile_acl(["example.com", "127.0.0.1:8123"])
        ok, _ = url_allowed(acl, "https://example.com/x")
        self.assertTrue(ok)
        ok, _ = url_allowed(acl, "http://127.0.0.1:8123/fixture")
        self.assertTrue(ok)   # explicit grant wins for loopback
        ok, reason = url_allowed(acl, "https://evil.example/x")
        self.assertFalse(ok)
        self.assertIn("not in egress ACL", reason)
        ok, reason = url_allowed(acl, "http://127.0.0.1:9999/x")
        self.assertFalse(ok)
        self.assertIn("not explicitly granted", reason)

    def test_effector_enforces_egress_before_any_network(self):
        eff = Effector(os.path.join(self.tmp.name if hasattr(self, "tmp")
                                    else tempfile.mkdtemp(), "ws"),
                       egress=compile_acl(["example.com"]))
        receipt = eff.execute({"kind": "fetch_url",
                               "url": "https://evil.example/x"}, "i-1")
        self.assertIn("egress:", receipt["error"])
        # no request ever left: the error is the ACL's, not a network one


class TestSelfUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "slots.json")
        self.manifest = {"version": "2026.10.5-edge.1",
                         "artifacts": [{"name": "kernel",
                                        "sha256": "a" * 64},
                                       {"name": "monitor",
                                        "sha256": "b" * 64}]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_manifest_validation(self):
        self.assertEqual(validate_manifest(self.manifest), "")
        self.assertNotEqual(validate_manifest({"version": "x"}), "")
        self.assertNotEqual(validate_manifest(
            {"version": "1", "artifacts": [{"name": "k",
                                            "sha256": "short"}]}), "")

    def test_apply_flips_and_rollback_restores(self):
        first = apply_update(self.state, self.manifest)
        self.assertEqual(first["slot"], "B")
        self.assertEqual(active_slot(self.state)["version"],
                         "2026.10.5-edge.1")
        back = rollback(self.state)
        self.assertEqual(back["slot"], "A")
        self.assertIsNone(active_slot(self.state)["version"])


class TestPowerCut(unittest.TestCase):
    def test_byte_truncations_repair_to_a_chain(self):
        """Guard: the repair claim already held before the review; it
        must keep holding."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "j.jsonl")
        led = Ledger(path, clock=logical_clock()).open()
        intent = {"kind": "device.command", "device": "valve-1",
                  "command": "set", "args": {"position": 7}}
        run_id = "pc"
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
                                     "capability": "device:valve-1:set",
                                     "reason": "setup"})
        fence = mint_fence(run_id, "i-1")
        led.append(EFFECT_COMMIT, {"run_id": run_id, "intent_id": "i-1",
                                   "fence": fence}, sync=True)
        led.append(EFFECT_EXECUTED, {"run_id": run_id, "intent_id": "i-1",
                                     "receipt": {"kind": "device_command"},
                                     "fence": fence}, sync=True)
        led.close()
        with open(path, "rb") as f:
            journal_bytes = f.read()
        report = powercut_trials(journal_bytes, chain_verifier)
        self.assertEqual(report["violations"], [])
        self.assertEqual(report["trials"], len(journal_bytes) + 1)
        self.assertEqual(report["outcomes"]["repaired"],
                         report["trials"])  # every cut repairs to a chain

    def test_a_cut_at_every_byte_resumes_without_a_second_fire(self):
        """The fencing claim, exercised. A real run is cut while the
        actuator is firing; for every byte offset of what was durable,
        the machine reboots and the kernel resumes, and the actuator's
        fires are counted ACROSS the cut.

        The old test truncated a FINISHED journal and looked for a
        duplicate receipt inside the prefix — which truncation can never
        produce. Nothing was ever resumed; the check could not fail."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cut = cut_while_firing(tmp.name)
        report = powercut_resume_trials(cut)
        self.assertEqual(report["violations"], [])
        self.assertEqual(report["trials"], len(cut["after_fire"]) + 1)
        # every state the cut can leave was actually resumed
        for regime in ("receipt survived",
                       "commit survived, receipt lost",
                       "admitted or proposed, no commit",
                       "model turn survived, nothing proposed",
                       "run started, intent never durable"):
            self.assertGreater(report["regimes"].get(regime, 0), 0, regime)

    def test_the_rule_itself_can_fail(self):
        """A check that cannot fail is not evidence. (Passes on the
        pre-review code too.)"""
        cut = {"intent_id": "i-1"}
        committed = [{"type": EFFECT_COMMIT,
                      "payload": {"intent_id": "i-1"}}]
        executed = [{"type": EFFECT_EXECUTED,
                     "payload": {"intent_id": "i-1"}}]
        superseded = [{"type": EFFECT_SUPERSEDED,
                       "payload": {"intent_id": "i-1"}}]
        lost = "commit survived, receipt lost"
        self.assertEqual(fencing_rule(lost, committed + superseded, 0, cut),
                         [])
        self.assertTrue(fencing_rule(lost, committed + superseded
                                     + executed, 1, cut))  # fired again
        self.assertTrue(fencing_rule(lost, committed + executed, 1, cut))
        # uncommitted work must happen exactly once, under one fence
        self.assertTrue(fencing_rule("admitted or proposed, no commit",
                                     [], 0, cut))  # vanished
        self.assertTrue(fencing_rule("admitted or proposed, no commit",
                                     executed, 1, cut))  # unfenced
        self.assertEqual(fencing_rule("admitted or proposed, no commit",
                                      committed + executed, 1, cut), [])
        done = "receipt survived"
        self.assertEqual(fencing_rule(done, committed + executed, 0, cut),
                         [])
        self.assertTrue(fencing_rule(done, committed + executed + executed,
                                     0, cut))  # executed twice


class TestOsTax(unittest.TestCase):
    def test_measured_taxes_are_positive_numbers(self):
        tax = os_tax_measure(n=30)
        for key in ("append_us_fsync", "append_us_window",
                    "record_bytes_fsync", "decision_us"):
            self.assertGreater(tax[key], 0, key)
        # window mode must not be slower than fsync mode on the same host
        self.assertLessEqual(tax["append_us_window"],
                             tax["append_us_fsync"] * 1.5)


if __name__ == "__main__":
    unittest.main()
