"""M24: the operator console — one command surface driven as an operator
would drive it: through the CLI, asserting on output and exit codes."""
import json
import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from harness_cli import main, EXIT_OK, EXIT_USAGE, EXIT_FAILURE  # noqa: E402


def run_cli(*argv):
    """Run the CLI capturing the JSON payload (tests use --json)."""
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(list(argv))
    out = buf.getvalue().strip()
    return code, (json.loads(out) if out else None)


class TestHarnessCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_scaffolds_and_is_idempotent(self):
        code, payload = run_cli("--json", "--root", self.root, "init")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["status"], "initialized")
        self.assertTrue(os.path.isfile(os.path.join(self.root,
                                                    "harness.json")))
        self.assertTrue(os.path.isfile(os.path.join(
            self.root, "workflows", "greeting.json")))
        self.assertTrue(os.path.isdir(os.path.join(self.root, "runs")))
        # second init reports without changing anything
        before = open(os.path.join(self.root, "harness.json")).read()
        code, payload = run_cli("--json", "--root", self.root, "init")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["status"], "exists")
        self.assertEqual(open(os.path.join(self.root,
                                           "harness.json")).read(), before)

    def test_init_outside_root(self):
        other = os.path.join(self.tmp.name, "elsewhere")
        code, payload = run_cli("--json", "--root", self.root,
                                "init", other)
        self.assertEqual(code, EXIT_OK)
        self.assertTrue(os.path.isfile(
            os.path.join(other, "harness.json")))

    def test_run_submit_status_list(self):
        run_cli("--json", "--root", self.root, "init")
        code, payload = run_cli(
            "--json", "--root", self.root, "run", "submit",
            "--goal", "say hello", "--cap", "allow_commands=true",
            "--run-id", "op-1", "--stub")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["outcome"], "finished")
        code, payload = run_cli("--json", "--root", self.root,
                                "run", "status", "op-1")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["outcome"], "finished")
        self.assertEqual(
            payload["answer"],
            "stub: nothing was executed for this goal "
            "(no model or steps were supplied)")
        self.assertGreater(payload["tokens_in"], 0)
        code, payload = run_cli("--json", "--root", self.root,
                                "run", "list", "--last", "5")
        self.assertEqual(code, EXIT_OK)
        self.assertTrue(any(r["run_id"] == "op-1"
                            for r in payload["runs"]))

    def test_run_status_unknown_is_usage_error(self):
        run_cli("--json", "--root", self.root, "init")
        code, payload = run_cli("--json", "--root", self.root,
                                "run", "status", "nope")
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("error", payload)

    def test_journal_verify_and_tail(self):
        run_cli("--json", "--root", self.root, "init")
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "verify me", "--run-id", "jv-1", "--stub")
        code, payload = run_cli("--json", "--root", self.root,
                                "journal", "verify")
        self.assertEqual(code, EXIT_OK)
        self.assertIs(payload["verified"], True)
        code, payload = run_cli("--json", "--root", self.root,
                                "journal", "verify", "jv-1")
        self.assertEqual(code, EXIT_OK)
        code, payload = run_cli("--json", "--root", self.root,
                                "journal", "tail", "-n", "3")
        self.assertEqual(code, EXIT_OK)
        self.assertLessEqual(len(payload["records"]), 3)

    def test_doctor_metrics_dashboard(self):
        run_cli("--json", "--root", self.root, "init")
        code, payload = run_cli("--json", "--root", self.root, "doctor")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("findings", payload)
        code, payload = run_cli("--json", "--root", self.root, "metrics")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("harnessos_", payload["metrics"])
        code, payload = run_cli("--json", "--root", self.root, "dashboard")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("total_runs", payload)

    def test_schedule_lifecycle(self):
        run_cli("--json", "--root", self.root, "init")
        code, payload = run_cli(
            "--json", "--root", self.root, "schedule", "add",
            "30 9 * * *", "morning report",
            "--cap", "allow_commands=true", "--id", "morning", "--stub")
        self.assertEqual(code, EXIT_OK)
        code, payload = run_cli("--json", "--root", self.root,
                                "schedule", "ls")
        self.assertIn("morning", payload["schedules"])
        self.assertIn("daily-checkin", payload["schedules"])
        code, payload = run_cli("--json", "--root", self.root,
                                "schedule", "rm", "morning")
        self.assertEqual(code, EXIT_OK)
        code, payload = run_cli("--json", "--root", self.root,
                                "schedule", "ls")
        self.assertNotIn("morning", payload["schedules"])
        # removing again is a usage error
        code, _ = run_cli("--json", "--root", self.root,
                          "schedule", "rm", "morning")
        self.assertEqual(code, EXIT_USAGE)

    def test_watch_once(self):
        run_cli("--json", "--root", self.root, "init")
        code, payload = run_cli("--json", "--root", self.root,
                                "watch", "--once")
        self.assertEqual(code, EXIT_OK)
        self.assertIs(payload["ticked"], True)

    def test_backup_restore_roundtrip(self):
        run_cli("--json", "--root", self.root, "init")
        code, payload = run_cli("--json", "--root", self.root, "backup")
        self.assertEqual(code, EXIT_OK)
        backup_dir = payload["backup_dir"]
        # corrupt the live system journal, then restore
        sysj = os.path.join(self.root, "runs", "system.journal.jsonl")
        with open(sysj, "a") as f:
            f.write('{"v": 1, "seq": 999, "bogus": true}\n')
        code, _ = run_cli("--json", "--root", self.root,
                          "journal", "verify")
        self.assertEqual(code, EXIT_FAILURE)  # the ledger caught it
        code, payload = run_cli("--json", "--root", self.root,
                                "restore", backup_dir)
        self.assertEqual(code, EXIT_OK)
        code, payload = run_cli("--json", "--root", self.root,
                                "journal", "verify")
        self.assertEqual(code, EXIT_OK)

    def test_approval_queue_flow(self):
        # manufacture a pending ask the way the agent does
        adir = os.path.join(self.root, "runs", "approvals")
        os.makedirs(adir, exist_ok=True)
        ask_path = os.path.join(adir, "r1.intent-1.ask.json")
        with open(ask_path, "w") as f:
            json.dump({"run_id": "r1", "intent_id": "intent-1",
                       "intent": {"kind": "run_command",
                                  "argv": ["curl", "x"]},
                       "reason": "ask policy"}, f)
        code, payload = run_cli("--json", "--root", self.root,
                                "approvals", "list")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["pending"], 1)
        code, payload = run_cli("--json", "--root", self.root,
                                "approvals", "decide",
                                "r1.intent-1.ask.json", "--approve")
        self.assertEqual(code, EXIT_OK)
        self.assertIs(payload["approved"], True)
        code, payload = run_cli("--json", "--root", self.root,
                                "approvals", "list")
        self.assertEqual(payload["pending"], 0)

    def test_text_output_and_usage(self):
        import io
        import contextlib
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), \
                contextlib.redirect_stderr(err):
            code = main(["--root", self.root, "run", "status", "ghost"])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("error", err.getvalue())
        # no command at all: usage
        code = main([])
        self.assertEqual(code, EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
