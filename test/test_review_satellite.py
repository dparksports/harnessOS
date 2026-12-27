"""Review remediation — the satellite modules. Regression tests for the
second-review findings, one class per finding:

  F1  dispatch: claim is atomic across processes; staleness is real
  F2  fleet: a dispatch ceiling is narrowed against explicit
      visitor_grants (default: none)
  F3  backup: restore is all-or-nothing (staged, swapped, cleaned up)
  F4  triggers: cursor moves only on new work; a trigger born at seq N
      fires only on records appended after N
  F5  story: the receipt's seal verifies through read_history and tells
      the truth about compacted journals
  F6  recovery/dispatch: a requeued job never re-executes a fenced
      committed effect (fencing.resume_effect_action agreement)
  F7  agents: agent names are plain names — the scenario sandbox can
      never be resolved outside runs_dir
  F8  improvement: verify_skill executes through the governed path with
      VERIFIER-chosen capabilities and expects
  F9  merkle: attestations and audit bundles cover compaction archives
  F10 dead code stays dead (pins)
  F11 journal readers answer the same after ledger.compact_journal
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")
sys.path.insert(0, SRC)

from ledger import (Ledger, LogicalClock, compact_journal,  # noqa: E402
                    read_history)
from protocol import (EFFECT_COMMIT, INTENT_ADMITTED, INTENT_PROPOSED,  # noqa: E402
                      MODEL_TURN, RUN_FINISHED, RUN_STARTED)
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)

STEPS = [{"kind": "intent", "intent": {
    "kind": "write_file", "path": "out.txt", "content": "x"}},
    {"kind": "final", "answer": "done"}]


def _sysj_records(runs_dir):
    path = os.path.join(runs_dir, "system.journal.jsonl")
    if not os.path.isfile(path):
        return []
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]


# ---------------------------------------------------------------------------
# F1 — dispatch: atomic claims, real staleness
# ---------------------------------------------------------------------------

class TestDispatchClaimAtomicity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.q = os.path.join(self.tmp.name, "queue")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fresh_claim_is_not_requeued_and_stale_one_is(self):
        from dispatch import Dispatcher
        d = Dispatcher(self.q)
        d.submit("job-1", {"goal": "long work", "steps": []})
        job = d.claim()
        self.assertIsNotNone(job)
        self.assertIn("claimed_at", job)
        # a LIVE worker may still be executing: the default horizon
        # never requeues a fresh claim (the old code requeued it, and a
        # second worker would have run the same job twice)
        self.assertEqual(d.requeue_stale(), 0)
        self.assertTrue(os.path.exists(
            os.path.join(self.q, "claimed", "job-1.json")))
        # explicit staleness: a claim older than the horizon returns
        self.assertEqual(d.requeue_stale(max_age_s=0), 1)
        self.assertTrue(os.path.exists(
            os.path.join(self.q, "pending", "job-1.json")))

    def test_completed_job_is_never_requeued(self):
        from dispatch import Dispatcher
        d = Dispatcher(self.q)
        d.submit("job-1", {"goal": "g", "steps": []})
        d.claim()
        d.complete("job-1", {"outcome": "finished"})
        self.assertEqual(d.requeue_stale(max_age_s=0), 0)

    def test_claim_is_atomic_across_processes(self):
        """Eight worker processes race on five jobs: every job is won by
        exactly one worker, no worker ever sees a partial or double
        claim, and every claim ends with a result."""
        from dispatch import Dispatcher
        d = Dispatcher(self.q)
        names = [f"race-{i}" for i in range(5)]
        for name in names:
            d.submit(name, {"goal": "g", "steps": []})
        child = (
            "import json, sys\n"
            "sys.path.insert(0, %r)\n"
            "from dispatch import Dispatcher\n"
            "d = Dispatcher(sys.argv[1])\n"
            "won = []\n"
            "while True:\n"
            "    job = d.claim(worker=sys.argv[2])\n"
            "    if job is None:\n"
            "        break\n"
            "    won.append(job['job_id'])\n"
            "    d.complete(job['job_id'], {'outcome': 'finished'})\n"
            "print(json.dumps(won))\n" % (SRC,)
        )
        procs = []
        for w in range(8):
            procs.append(subprocess.Popen(
                [sys.executable, "-c", child, self.q, f"worker-{w}"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True))
        wins = []
        for p in procs:
            out, err = p.communicate(timeout=120)
            self.assertEqual(p.returncode, 0,
                             f"worker crashed: {err}\n{out}")
            wins.extend(json.loads(out.strip()))
        # exactly-once: every job claimed precisely once across ALL
        # processes — the old move-based claim could crash a loser or
        # (off-POSIX) hand one job to two workers
        self.assertEqual(sorted(wins), sorted(names))
        self.assertEqual(len(wins), len(set(wins)))
        for name in names:
            self.assertIsNotNone(d.poll_result(name))

    def test_torn_pending_file_never_crashes_the_claim_loop(self):
        """Guard: this already held before the review; it must keep
        holding."""
        from dispatch import Dispatcher
        d = Dispatcher(self.q)
        with open(os.path.join(self.q, "pending", "torn.json"), "w") as f:
            f.write('{"job_id": "torn", "spe')
        d.submit("good", {"goal": "g", "steps": []})
        job = d.claim()
        self.assertEqual(job["job_id"], "good")


# ---------------------------------------------------------------------------
# F2 — fleet: visitor capabilities are attenuated
# ---------------------------------------------------------------------------

class TestVisitorCapabilityAttenuation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "fleet")
        self.a = os.path.join(self.root, "node-a")
        self.b = os.path.join(self.root, "node-b")
        RunManager(self.a, max_workers=1)
        RunManager(self.b, max_workers=1)
        from fleet import Fleet
        self.fleet = Fleet(self.root)
        self.manifest_b = self.fleet.register(self.b, name="beta")

    def tearDown(self):
        self.tmp.cleanup()

    def _dispatch(self, ceiling, job_id="vis-job"):
        return self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="remote work",
            steps=STEPS, capability_ceiling=ceiling, job_id=job_id)

    def test_ceiling_beyond_visitor_grants_is_refused(self):
        from fleet import PeerWorker
        self._dispatch({"allow_commands": ["rm", "-rf"],
                        "allow_spawn": True})
        w = PeerWorker(self.root, self.b, name="beta")  # default: no grants
        receipt = w.work_one()
        self.assertIsNotNone(receipt)
        # refused on the record — the old code copied allow_spawn/True
        # and any unknown key straight into the visitor's capabilities
        self.assertEqual(receipt["outcome"], "refused")
        self.assertIn("escalation denied", receipt["reason"])
        self.assertIsNone(receipt["remote_run_id"])
        # nothing executed: no run journal for this job on the peer
        self.assertFalse(os.path.exists(os.path.join(
            self.b, "dispatched-vis-job", "journal.jsonl")))
        refusals = [r for r in _sysj_records(self.b)
                    if r["type"] == "dispatch.refused"]
        self.assertEqual(len(refusals), 1)

    def test_visitor_gets_exactly_what_is_granted_no_more(self):
        from fleet import PeerWorker
        self._dispatch({"allow_commands": ["echo"]}, job_id="vis-ok")
        w = PeerWorker(self.root, self.b, name="beta",
                       visitor_grants={"allow_commands": ["echo", "rm"]})
        receipt = w.work_one()
        self.assertEqual(receipt["outcome"], "finished")
        jp = os.path.join(self.b, "dispatched-vis-ok", "journal.jsonl")
        recs = [json.loads(l) for l in open(jp) if l.strip()]
        started = next(r for r in recs if r["type"] == "run.started")
        caps = started["payload"]["capabilities"]
        self.assertEqual(caps.get("allow_commands"), ["echo"])
        self.assertTrue(caps.get("unattended"))  # M23-3 holds

    def test_unknown_ceiling_keys_cannot_ride_through(self):
        from fleet import PeerWorker
        # a key the node grants visitors nothing for: refused, not
        # silently passed (the old code copied unknown keys verbatim)
        self._dispatch({"allow_update": True}, job_id="vis-upd")
        w = PeerWorker(self.root, self.b, name="beta")
        receipt = w.work_one()
        self.assertEqual(receipt["outcome"], "refused")

    def test_malformed_payload_is_refused_not_masked(self):
        from dispatch import Dispatcher
        from fleet import PeerWorker
        d = Dispatcher(os.path.join(self.root, "dispatch"))
        # hand-plant a job whose payload is not a dispatch at all
        with open(os.path.join(d.pending, "bad.json"), "w") as f:
            json.dump({"job_id": "bad", "spec": {"steps": "not-a-list"}},
                      f)
        w = PeerWorker(self.root, self.b, name="beta")
        receipt = w.work_one()
        self.assertEqual(receipt["outcome"], "refused")
        self.assertIn("malformed", receipt["reason"])


# ---------------------------------------------------------------------------
# F3 — backup: restore is all-or-nothing
# ---------------------------------------------------------------------------

class TestTransactionalRestore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        mgr = RunManager(self.runs, max_workers=1)
        mgr.submit(RunSpec(goal="backup drill", run_id="drill",
                           capabilities={"allow_commands": []},
                           steps=STEPS, clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        self.dest_parent = os.path.join(self.tmp.name, "backups")
        from backup import backup_namespace
        self.report = backup_namespace(self.runs, self.dest_parent)

    def tearDown(self):
        self.tmp.cleanup()

    def test_failure_midway_leaves_no_half_namespace(self):
        import shutil
        from backup import restore_namespace
        real_copy2 = shutil.copy2
        calls = {"n": 0}

        def flaky(src, dst, **kw):
            calls["n"] += 1
            if calls["n"] == 3:
                raise OSError("simulated disk full")
            return real_copy2(src, dst, **kw)

        dest = os.path.join(self.tmp.name, "restored")
        shutil.copy2 = flaky
        try:
            with self.assertRaises(OSError):
                restore_namespace(self.report["backup_dir"], dest)
        finally:
            shutil.copy2 = real_copy2
        # the old code left the first files in place — a namespace that
        # looks restored but is not
        self.assertFalse(os.path.exists(dest))
        leftovers = [n for n in os.listdir(self.tmp.name)
                     if "restore-staging" in n or "previous" in n]
        self.assertEqual(leftovers, [])

    def test_failure_over_an_existing_dest_keeps_the_old_one(self):
        """Guard: this already held before the review; it must keep
        holding."""
        import shutil
        from backup import restore_namespace
        dest = os.path.join(self.tmp.name, "live")
        os.makedirs(dest)
        with open(os.path.join(dest, "precious.txt"), "w") as f:
            f.write("the old namespace")
        real_copy2 = shutil.copy2
        calls = {"n": 0}

        def flaky(src, dst, **kw):
            calls["n"] += 1
            if calls["n"] >= 2:
                raise OSError("simulated crash")
            return real_copy2(src, dst, **kw)

        shutil.copy2 = flaky
        try:
            with self.assertRaises(OSError):
                restore_namespace(self.report["backup_dir"], dest)
        finally:
            shutil.copy2 = real_copy2
        self.assertEqual(open(os.path.join(dest, "precious.txt")).read(),
                         "the old namespace")
        leftovers = [n for n in os.listdir(self.tmp.name)
                     if "restore-staging" in n or "previous" in n]
        self.assertEqual(leftovers, [])

    def test_successful_restore_still_swaps_and_completes(self):
        from backup import restore_namespace
        dest = os.path.join(self.tmp.name, "live")
        os.makedirs(dest)
        with open(os.path.join(dest, "stale.txt"), "w") as f:
            f.write("junk from the old namespace")
        result = restore_namespace(self.report["backup_dir"], dest)
        self.assertGreater(result["restored"], 0)
        self.assertFalse(os.path.exists(os.path.join(dest, "stale.txt")))
        self.assertTrue(os.path.exists(
            os.path.join(dest, "drill", "journal.jsonl")))


# ---------------------------------------------------------------------------
# F4 — triggers: cursor discipline and the birth anchor
# ---------------------------------------------------------------------------

def _ledger_records(path, count, run_id):
    led = Ledger(path, clock=LogicalClock(BASE_MS)).open()
    for i in range(count):
        led.append(RUN_STARTED, {"run_id": f"{run_id}-{i}",
                                 "goal": "seed"})
    led.close()


class TestTriggerCursorDiscipline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")

    def tearDown(self):
        self.tmp.cleanup()

    def _registry(self, mgr=None):
        from triggers import TriggerRegistry
        return TriggerRegistry(self.runs, mgr or RunManager(self.runs))

    def test_quiet_ticks_do_not_append_cursor_records(self):
        sysj = os.path.join(self.runs, "system.journal.jsonl")
        _ledger_records(sysj, 2, "old")
        mgr = RunManager(self.runs, max_workers=1)
        trig = self._registry(mgr)
        trig.create("journal", {"record_type": "run.started"},
                    {"goal": "react", "steps": STEPS}, trigger_id="t-1")
        trig_path = os.path.join(self.runs, "triggers.journal.jsonl")

        def journal_len():
            with open(trig_path) as f:
                return sum(1 for l in f if l.strip())

        trig.check_journal(_sysj_records(self.runs))
        after_first = journal_len()
        # two quiet ticks: the old code appended a cursor each tick —
        # the trigger journal grew forever on an idle watch
        trig.check_journal(_sysj_records(self.runs))
        trig.check_journal(_sysj_records(self.runs))
        self.assertEqual(journal_len(), after_first)

    def test_new_trigger_ignores_records_older_than_itself(self):
        sysj = os.path.join(self.runs, "system.journal.jsonl")
        # records exist BEFORE the registry/trigger is ever created and
        # the manager's sysj was never opened (the old code anchored the
        # boot cursor at -1 from its empty memory and fired on these)
        _ledger_records(sysj, 3, "old")
        mgr = RunManager(self.runs, max_workers=1)  # sysj unopened
        trig = self._registry(mgr)
        trig.create("journal", {"record_type": "run.started"},
                    {"goal": "react", "steps": STEPS}, trigger_id="t-1")
        fired = trig.check_journal(_sysj_records(self.runs))
        self.assertEqual(fired, [])
        # a genuinely NEW record fires exactly once
        led = Ledger(sysj, clock=LogicalClock(BASE_MS)).open()
        led.append(RUN_STARTED, {"run_id": "fresh", "goal": "seed"})
        led.close()
        fired = trig.check_journal(_sysj_records(self.runs))
        self.assertEqual(len(fired), 1)
        self.assertEqual(fired[0]["params"]["seq"], 3)

    def test_boundary_record_at_the_birth_seq_does_not_fire(self):
        sysj = os.path.join(self.runs, "system.journal.jsonl")
        _ledger_records(sysj, 2, "old")  # head seq = 1
        trig = self._registry()
        trig.create("journal", {"record_type": "run.started"},
                    {"goal": "react", "steps": STEPS}, trigger_id="t-1")
        # re-feed the exact records the trigger was born among —
        # including the boundary record at its own created_at_seq
        fired = trig.check_journal(_sysj_records(self.runs))
        self.assertEqual(fired, [])

    def test_cursor_survives_a_restart_and_skips_old_records(self):
        """Guard: this already held before the review; it must keep
        holding."""
        sysj = os.path.join(self.runs, "system.journal.jsonl")
        mgr = RunManager(self.runs, max_workers=1)
        trig = self._registry(mgr)
        trig.create("journal", {"record_type": "run.started"},
                    {"goal": "react", "steps": STEPS}, trigger_id="t-1")
        led = Ledger(sysj, clock=LogicalClock(BASE_MS)).open()
        led.append(RUN_STARTED, {"run_id": "r1", "goal": "seed"})
        led.close()
        fired = trig.check_journal(_sysj_records(self.runs))
        self.assertEqual(len(fired), 1)
        # a fresh registry (a restarted process) does not re-fire
        trig2 = self._registry()
        self.assertEqual(trig2.check_journal(_sysj_records(self.runs)), [])


# ---------------------------------------------------------------------------
# F5 — story: the receipt's seal is honest about compaction
# ---------------------------------------------------------------------------

class TestReceiptSeal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs)
        jp = os.path.join(self.runs, "sealed-run", "journal.jsonl")
        led = Ledger(jp, clock=LogicalClock(BASE_MS)).open()
        led.append(RUN_STARTED, {"run_id": "sealed-run", "goal": "work",
                                 "capabilities": {}})
        for i in range(4):
            led.append(MODEL_TURN, {"run_id": "sealed-run", "index": i,
                                    "usage": {"input_tokens": 10,
                                              "output_tokens": 5}})
        led.append(RUN_FINISHED, {"run_id": "sealed-run",
                                  "answer": "done"})
        led.close()
        self.jp = jp

    def tearDown(self):
        self.tmp.cleanup()

    def _live_records(self):
        with open(self.jp) as f:
            return [json.loads(l) for l in f if l.strip()]

    def test_seal_verifies_a_compacted_journal_through_its_path(self):
        from story import render_receipt
        compact_journal(self.jp, keep_tail=1)
        receipt = render_receipt(self._live_records(), "sealed-run",
                                 journal_path=self.jp)
        self.assertIn("verified", receipt["seal"])
        # and the receipt still knows the whole run's cost: the
        # archived model turns count again
        self.assertEqual(receipt["tokens"]["in"], 40)

    def test_seal_reports_a_tampered_archive_as_broken(self):
        from story import render_receipt
        info = compact_journal(self.jp, keep_tail=1)
        with open(info["archive"]) as f:
            seg = [json.loads(l) for l in f if l.strip()]
        seg[0]["payload"]["goal"] = "the tampered goal"
        with open(info["archive"], "w") as f:
            for r in seg:
                f.write(json.dumps(r) + "\n")
        receipt = render_receipt(self._live_records(), "sealed-run",
                                 journal_path=self.jp)
        self.assertTrue(receipt["seal"].startswith("BROKEN"))
        self.assertIn("altered", receipt["seal"])

    def test_seal_without_a_path_never_claims_verified_after_compaction(
            self):
        from story import render_receipt
        compact_journal(self.jp, keep_tail=1)
        receipt = render_receipt(self._live_records(), "sealed-run")
        # the old code said "verified" or "BROKEN" over a partial view —
        # both lies; now it asks for the path instead of guessing
        self.assertTrue(receipt["seal"].startswith("incomplete"))
        self.assertNotIn("verified", receipt["seal"].split(":")[0])

    def test_seal_still_verifies_an_uncompacted_journal(self):
        """Guard: this already held before the review; it must keep
        holding."""
        from story import render_receipt
        receipt = render_receipt(self._live_records(), "sealed-run")
        self.assertIn("verified", receipt["seal"])


# ---------------------------------------------------------------------------
# F6 — recovery rule 3 agrees with fencing
# ---------------------------------------------------------------------------

class TestRequeuedDispatchRespectsFencing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "fleet")
        self.a = os.path.join(self.root, "a")
        self.b = os.path.join(self.root, "b")
        RunManager(self.a, max_workers=1)
        RunManager(self.b, max_workers=1)
        from fleet import Fleet
        self.fleet = Fleet(self.root)
        self.manifest_b = self.fleet.register(self.b, name="beta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_requeued_job_supersedes_a_committed_non_idempotent_effect(
            self):
        """Worker one commits the fence for device.command (durable),
        fires the bolt, and dies before the receipt. The requeued job
        resumes the SAME run on the peer: fencing says SUPERSEDED — the
        dangling intent is never re-executed."""
        from dispatch import Dispatcher
        from fencing import mint_fence
        from fleet import PeerWorker
        intent = {"kind": "device.command", "device": "bolt-1",
                  "command": "fire", "args": {}}
        job_id = self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="fire the bolt",
            steps=[{"kind": "intent", "intent": intent},
                   {"kind": "final", "answer": "fired"}],
            capability_ceiling={"allow_devices": ["bolt-1"]},
            job_id="fence-job")
        run_id = "dispatched-fence-job"
        journal_path = os.path.join(self.b, run_id, "journal.jsonl")
        led = Ledger(journal_path, clock=LogicalClock(BASE_MS)).open()
        led.append(RUN_STARTED, {"run_id": run_id,
                                 "goal": "fire the bolt",
                                 "capabilities": {}})
        led.append(MODEL_TURN, {"run_id": run_id, "index": 0,
                                "response": {"kind": "intent",
                                             "intent": intent},
                                "usage": {"input_tokens": 1,
                                          "output_tokens": 1}})
        led.append(INTENT_PROPOSED, {"run_id": run_id,
                                     "intent_id": "intent-1",
                                     "intent": intent})
        led.append(INTENT_ADMITTED, {"run_id": run_id,
                                     "intent_id": "intent-1",
                                     "capability": "device:bolt-1:fire",
                                     "reason": "dispatch"})
        fence = mint_fence(run_id, "intent-1")
        led.append(EFFECT_COMMIT, {"run_id": run_id,
                                   "intent_id": "intent-1",
                                   "fence": fence}, sync=True)
        led.close()
        # worker one holds the claim and dies; recovery requeues it
        d = Dispatcher(os.path.join(self.root, "dispatch"))
        self.assertIsNotNone(d.claim())
        self.assertEqual(d.requeue_stale(max_age_s=0), 1)
        # the SAME node picks it up: the run resumes, not restarts
        w = PeerWorker(self.root, self.b, name="beta",
                       visitor_grants={"allow_devices": ["bolt-1"]})
        receipt = w.work_one()
        self.assertEqual(receipt["outcome"], "finished")
        recs = read_history(journal_path)
        superseded = [r for r in recs if r["type"] == "effect.superseded"]
        self.assertEqual(len(superseded), 1)
        self.assertEqual(superseded[0]["payload"]["fence"], fence)
        # the dangling intent-1 never gained a receipt: never re-fired
        self.assertFalse([r for r in recs
                          if r["type"] == "effect.executed" and
                          r["payload"].get("intent_id") == "intent-1"])

    def test_reconcile_covers_the_dispatch_queue(self):
        from dispatch import Dispatcher
        from recovery import reconcile
        d = Dispatcher(os.path.join(self.root, "dispatch"))
        self.fleet.dispatch(self.a, self.manifest_b["node_id"],
                            goal="remote work", steps=STEPS,
                            capability_ceiling={"allow_commands": []},
                            job_id="rq-job")
        self.assertIsNotNone(d.claim())
        counts = reconcile(self.a, RunManager(self.a, max_workers=1),
                           dispatch_dir=os.path.join(self.root,
                                                     "dispatch"),
                           max_age_s=0)
        self.assertEqual(counts["dispatch_jobs_requeued"], 1)
        # a live claim stays put
        self.assertIsNotNone(d.claim())
        counts = reconcile(self.a, RunManager(self.a, max_workers=1),
                           dispatch_dir=os.path.join(self.root,
                                                     "dispatch"))
        self.assertEqual(counts["dispatch_jobs_requeued"], 0)


# ---------------------------------------------------------------------------
# F7 — agents: the sandbox is a plain name away from nothing
# ---------------------------------------------------------------------------

class TestAgentNameTraversal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs)
        self.victim = os.path.join(self.tmp.name, "victim")
        os.makedirs(os.path.join(self.victim, "payload"))
        with open(os.path.join(self.victim, "payload", "keep.txt"),
                  "w") as f:
            f.write("precious")
        from registry import Registry
        self.registry = Registry(os.path.join(self.runs, "reg"))
        self.content = {"version": "1.0", "goal_template": "g",
                        "capabilities": {},
                        "steps": [{"kind": "final", "answer": "ok"}],
                        "scenarios": [{"expect": "finished",
                                       "inputs": {}}]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_deploy_rejects_traversal_names_before_touching_disk(self):
        from agents import deploy
        for name in ("../../victim/payload", "/tmp/abs-escape", "..",
                     "sub/dir", ".", "ok name with slash/"):
            with self.assertRaises(ValueError, msg=name):
                deploy(self.runs, self.registry, name, self.content)
        # the old code rmtree'd the resolved path: victim gone
        self.assertTrue(os.path.exists(
            os.path.join(self.victim, "payload", "keep.txt")))

    def test_scenario_suite_rejects_traversal_names(self):
        """Guard: this already held before the review; it must keep
        holding."""
        from agents import run_scenario_suite
        with self.assertRaises(ValueError):
            run_scenario_suite(self.runs, self.registry,
                               "../victim/payload")
        self.assertTrue(os.path.exists(
            os.path.join(self.victim, "payload", "keep.txt")))

    def test_plain_names_still_deploy(self):
        """Guard: this already held before the review; it must keep
        holding."""
        from agents import deploy
        result = deploy(self.runs, self.registry, "greeter",
                        self.content)
        self.assertEqual(result["scenarios_passed"], 1)
        self.assertTrue(os.path.exists(
            os.path.join(self.runs, "scenarios", "greeter")))


# ---------------------------------------------------------------------------
# F8 — improvement: verification is governed execution
# ---------------------------------------------------------------------------

class TestVerifySkillGoverned(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        from registry import Registry
        self.registry = Registry(self.runs)
        self.skill = {"steps": [
            {"kind": "intent", "intent": {
                "kind": "run_command", "argv": ["echo", "hello"]}},
            {"kind": "final", "answer": "greeted"}],
            "required_capabilities": {"allow_commands": ["echo"]},
            "params": []}
        self.registry.register("skill", "greeter", self.skill, "trainer")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parametrized_skill_is_no_longer_a_rubber_stamp(self):
        from improvement import verify_skill
        skill = dict(self.skill, params=["target"],
                     steps=[{"kind": "intent", "intent": {
                         "kind": "run_command",
                         "argv": ["echo", "{{target}}"]}},
                         {"kind": "final", "answer": "greeted"}])
        self.registry.register("skill", "parameterized", skill, "trainer")
        # the old code returned True for ANY parameterized skill without
        # executing a single step; now the verifier grants nothing, so
        # the governed echo is refused and the skill stays unverified
        report = verify_skill("parameterized", self.registry, self.runs)
        self.assertFalse(report["verified"])
        # and with the working grant it genuinely executes and passes
        report = verify_skill("parameterized", self.registry, self.runs,
                              capabilities={"allow_commands": ["echo"]},
                              expect={"effect_kinds": ["run_command"]})
        self.assertTrue(report["verified"], report)

    def test_verifier_caps_decide_not_the_skills_own_envelope(self):
        from improvement import verify_skill
        # verifier grants NOTHING: the echo is refused on the record and
        # the skill is not verified — its fate follows the verifier's
        # grant, never the skill's own declared envelope
        report = verify_skill("greeter", self.registry, self.runs,
                              capabilities={})
        self.assertFalse(report["verified"])
        self.assertIn("refused", report["reason"])
        # a skill that DEMANDS more than the verifier is willing to
        # grant stays unverified (this is what makes the check
        # non-circular: declaring capabilities buys nothing)
        demanding = dict(self.skill, required_capabilities={
            "allow_commands": ["echo", "rm", "-rf", "/"]})
        self.registry.register("skill", "demanding", demanding, "trainer")
        report = verify_skill("demanding", self.registry, self.runs,
                              capabilities={"allow_commands": ["echo"]})
        self.assertFalse(report["verified"])
        self.assertIn("escalation denied", report["reason"])
        # the verifier grants exactly what the scenario needs: now it
        # runs, governed, and passes
        report = verify_skill("greeter", self.registry, self.runs,
                              capabilities={"allow_commands": ["echo"]})
        self.assertTrue(report["verified"], report)
        recs = read_history(os.path.join(
            self.runs, report["run_id"], "journal.jsonl"))
        started = next(r for r in recs if r["type"] == "run.started")
        self.assertEqual(started["payload"]["capabilities"]
                         .get("allow_commands"), ["echo"])
        self.assertTrue(any(r["type"] == "effect.executed" and
                            r["payload"]["intent_id"].endswith(".s1")
                            for r in recs))

    def test_expectations_must_hold(self):
        from improvement import verify_skill
        ok = {"allow_commands": ["echo"]}
        report = verify_skill("greeter", self.registry, self.runs,
                              capabilities=ok,
                              expect={"effect_kinds": ["run_command"],
                                      "answer_contains": "greeted"})
        self.assertTrue(report["verified"], report)
        report = verify_skill("greeter", self.registry, self.runs,
                              capabilities=ok,
                              expect={"answer_contains": "NEVER SAID"})
        self.assertFalse(report["verified"])
        self.assertIn("answer", report["reason"])

    def test_unknown_skill_is_not_verified(self):
        from improvement import verify_skill
        report = verify_skill("ghost", self.registry, self.runs)
        self.assertFalse(report["verified"])


# ---------------------------------------------------------------------------
# F9 — merkle: the audit covers compaction archives
# ---------------------------------------------------------------------------

class TestAuditCoversCompaction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.runs)
        jp = os.path.join(self.runs, "aud", "journal.jsonl")
        led = Ledger(jp, clock=LogicalClock(BASE_MS)).open()
        for i in range(30):
            led.append(MODEL_TURN, {"run_id": "aud", "index": i,
                                    "usage": {"input_tokens": 1,
                                              "output_tokens": 1}})
        led.append(RUN_FINISHED, {"run_id": "aud", "answer": "done"})
        led.close()
        self.jp = jp

    def tearDown(self):
        self.tmp.cleanup()

    def test_audit_bundle_covers_archived_records(self):
        from merkle import audit_export
        before = audit_export(self.runs, "aud")
        self.assertEqual(before["manifest"]["record_count"], 31)
        compact_journal(self.jp, keep_tail=1)
        after = audit_export(self.runs, "aud")
        # the old bundle covered only the live slice: 2 records,
        # silently. Now the root manifest spans the whole history.
        self.assertEqual(after["manifest"]["record_count"], 31)
        self.assertEqual(after["covers"]["archived_records"], 29)
        self.assertTrue(after["chain_verified"])
        self.assertIn("full history", after["covers"]["history"])

    def test_attestation_spans_the_compacted_history(self):
        from merkle import attest, verify_attestation
        from registry import Registry
        reg = Registry(self.runs)
        compact_journal(self.jp, keep_tail=1)
        att = attest(self.jp, reg, signer_key="auditor-key")
        manifest = att["manifest"]
        self.assertEqual(manifest["record_count"], 31)
        self.assertEqual(manifest["coverage"]["archived_records"], 29)
        self.assertTrue(verify_attestation(att, "auditor-key"))
        self.assertFalse(verify_attestation(att, "wrong-key"))

    def test_a_tampered_archive_is_reported_not_hidden(self):
        from merkle import audit_export
        info = compact_journal(self.jp, keep_tail=1)
        raw = open(info["archive"], "rb").read()
        with open(info["archive"], "wb") as f:
            f.write(raw.replace(b'"index":5,', b'"index":500,'))
        bundle = audit_export(self.runs, "aud")
        self.assertFalse(bundle["chain_verified"])
        self.assertIn("BROKEN", bundle["covers"]["history"])


# ---------------------------------------------------------------------------
# F10 — dead code stays dead
# ---------------------------------------------------------------------------

class TestDeadCodePins(unittest.TestCase):
    def test_doctor_defines_load_once(self):
        import doctor
        src = open(doctor.__file__).read()
        self.assertEqual(src.count("def _load("), 1)

    def test_metrics_has_no_stray_docstring_between_functions(self):
        import metrics
        src = open(metrics.__file__).read()
        self.assertEqual(
            src.count('"""Emit a Prometheus counter metric line."""'), 1)
        self.assertNotIn("\n\n        \"\"\"Emit", src)

    def test_deps_dependencies_has_no_dead_reverse_index(self):
        import deps
        src = open(deps.__file__).read()
        within = src.split("def dependencies", 1)[1].split(
            "def dependents", 1)[0]
        self.assertNotIn("reverse", within)

    def test_signing_test_file_has_one_make_package(self):
        path = os.path.join(REPO, "test", "test_m9_signing.py")
        src = open(path).read()
        self.assertEqual(src.count("def make_package("), 1)


# ---------------------------------------------------------------------------
# F11 — compaction cannot change what the readers answer
# ---------------------------------------------------------------------------

class TestReadersSurviveCompaction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "fleet")
        self.a = os.path.join(self.root, "a")
        self.b = os.path.join(self.root, "b")
        RunManager(self.a, max_workers=1)
        RunManager(self.b, max_workers=1)
        from fleet import Fleet
        self.fleet = Fleet(self.root)
        self.manifest_b = self.fleet.register(self.b, name="beta")

    def tearDown(self):
        self.tmp.cleanup()

    def test_merge_timeline_includes_a_compacted_run_journal(self):
        self.fleet.register(self.a, name="alpha")
        mgr = RunManager(self.a, max_workers=1)
        mgr.submit(RunSpec(goal="merged work", run_id="m-run",
                           capabilities={"allow_commands": []},
                           steps=[{"kind": "final", "answer": "done"}],
                           clock=LogicalClock(BASE_MS)))
        mgr.run_all()
        jp = os.path.join(self.a, "m-run", "journal.jsonl")
        compact_journal(jp, keep_tail=1)
        # run.started now lives only in the archive (run.finished is the
        # kept tail) — a reader of the live file alone never sees it
        with open(jp) as f:
            self.assertNotIn('"run.started"', f.read())
        merged = self.fleet.merge()
        self.assertEqual(merged["broken"], [])
        run_types = [e["type"] for e in merged["events"]
                     if e.get("run") == "m-run"]
        self.assertIn("run.started", run_types)  # the archived record
        self.assertIn("run.finished", run_types)

    def test_reconcile_does_not_replay_runs_compaction_archived(self):
        """A schedule run that FINISHED has its sched.completed record
        archived by compaction — a reader of the live file alone would
        conclude it never finished and replay a finished run."""
        from recovery import reconcile
        from schedules import ScheduleRunner
        mgr1 = RunManager(self.a, max_workers=1)
        runner = ScheduleRunner(self.a, mgr1)
        runner.create("* * * * *", "digest",
                      capabilities={"allow_commands": []},
                      steps=[{"kind": "final", "answer": "recovered"}],
                      schedule_id="digest", created_ms=BASE_MS)
        runner.tick(BASE_MS + 120 * 1000)
        mgr1.run_all()  # the fired run drains: sched.completed lands
        sysj_path = os.path.join(self.a, "system.journal.jsonl")
        mgr1.sysj.open()
        mgr1.sysj.append(RUN_STARTED, {"run_id": "pusher", "goal": "push"})
        mgr1.sysj.close()
        compact_journal(sysj_path, keep_tail=1)  # archives the receipt
        live = _sysj_records(self.a)
        self.assertFalse(any(r["type"] == "sched.completed" for r in live))
        mgr2 = RunManager(self.a, max_workers=1)
        counts = reconcile(self.a, mgr2)
        self.assertEqual(counts["schedule_runs_replayed"], 0)
        self.assertEqual(counts["trigger_runs_replayed"], 0)

    def test_triggers_survive_their_own_journal_compaction(self):
        from triggers import TriggerRegistry
        trig = TriggerRegistry(self.runs_a(), RunManager(self.runs_a()))
        trig.create("journal", {"record_type": "run.started"},
                    {"goal": "react", "steps": STEPS}, trigger_id="t-1")
        trig.create("journal", {"record_type": "run.finished"},
                    {"goal": "other", "steps": STEPS}, trigger_id="t-2")
        trig.delete("t-2")
        trig.journal.close()
        compact_journal(trig.journal.path, keep_tail=1)
        trig2 = TriggerRegistry(self.runs_a(), None)
        self.assertIn("t-1", trig2.list())
        self.assertNotIn("t-2", trig2.list())  # still deleted

    def runs_a(self):
        path = os.path.join(self.tmp.name, "trig-runs")
        os.makedirs(path, exist_ok=True)
        return path

    def test_schedules_survive_their_own_journal_compaction(self):
        from schedules import ScheduleRunner
        runs = os.path.join(self.tmp.name, "sched-runs")
        runner = ScheduleRunner(runs, None)
        runner.create("* * * * *", "digest",
                      capabilities={"allow_commands": []},
                      steps=[{"kind": "final", "answer": "x"}],
                      schedule_id="digest", created_ms=BASE_MS)
        runner.tick(BASE_MS + 120 * 1000)
        compact_journal(runner.journal.path, keep_tail=1)
        runner2 = ScheduleRunner(runs, None)
        self.assertIn("digest", runner2.list())
        # the archived fired slot still anchors the next fire: no
        # re-fire of slot 1 at the next minute tick
        fired_slots = [r["payload"].get("slot_ms") for r in
                       runner2._records() if r["type"] == "schedule.fired"]
        self.assertEqual(fired_slots, [BASE_MS + 60 * 1000])
        due = runner2.due(BASE_MS + 121 * 1000)
        self.assertEqual([slot for _, _, slot in due],
                         [BASE_MS + 120 * 1000])

    def test_fleet_reputation_survives_sysj_compaction(self):
        from fleet import peer_reputation
        job_id = self.fleet.dispatch(
            self.a, self.manifest_b["node_id"], goal="remote work",
            steps=STEPS, capability_ceiling={"allow_commands": []},
            job_id="rep-job")
        from fleet import PeerWorker
        PeerWorker(self.root, self.b, name="beta").work_one()
        self.fleet.poll(self.a, job_id)
        sysj_path = os.path.join(self.a, "system.journal.jsonl")
        mgr = self.fleet._manager(self.a)
        mgr.sysj.open()
        mgr.sysj.append(RUN_STARTED, {"run_id": "pusher", "goal": "push"})
        mgr.sysj.close()
        compact_journal(sysj_path, keep_tail=1)
        live = _sysj_records(self.a)
        self.assertFalse(any(r["type"] == "dispatch.received"
                             for r in live))
        rep = peer_reputation(read_history(sysj_path))
        self.assertIn(self.manifest_b["node_id"], rep)
        self.assertEqual(rep[self.manifest_b["node_id"]]["finished"], 1)


if __name__ == "__main__":
    unittest.main()
