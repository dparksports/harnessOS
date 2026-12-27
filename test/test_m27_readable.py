"""M27: the readable OS — journals become stories, decisions become
sentences, projects become reports a non-technical reader can audit."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import LogicalClock  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

BASE_MS = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
CURL = {"kind": "run_command", "argv": ["curl", "https://x.example"]}


def run_cli(*argv):
    import io
    import contextlib
    from harness_cli import main
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(list(argv))
    out = buf.getvalue().strip()
    return code, (json.loads(out) if out else None)


class StoryProject(unittest.TestCase):
    """A project whose one run contains the whole story: work, a
    refusal, and a finish."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        code, _ = run_cli(
            "--json", "--root", self.root, "run", "submit",
            "--goal", "fetch the report", "--run-id", "story-1",
            "--steps-file", self._steps_file())
        self.assertEqual(code, 0)

    def tearDown(self):
        self.tmp.cleanup()

    def _steps_file(self):
        path = os.path.join(self.tmp.name, "steps.json")
        with open(path, "w") as f:
            json.dump([{"kind": "intent", "intent": {
                "kind": "write_file", "path": "report.txt",
                "content": "the report"}},
                {"kind": "intent", "intent": CURL},
                {"kind": "final", "answer": "report done"}], f)
        return path

    def test_story_reads_as_narrative(self):
        from story import render_story
        records = [json.loads(l) for l in open(
            os.path.join(self.root, "runs", "story-1", "journal.jsonl"))
            if l.strip()]
        lines = render_story(records, "story-1")
        text = "\n".join(lines)
        self.assertIn('Hired, with the goal: "fetch the report"', text)
        self.assertIn("Wanted to write_file report.txt", text)
        self.assertIn("Did it: wrote report.txt", text)
        self.assertIn("The OS refused it: program 'curl' not in "
                      "allow_commands", text)
        self.assertIn('Reported back: "report done"', text)

    def test_receipt_summarizes_with_seal(self):
        from story import render_receipt, receipt_text
        records = [json.loads(l) for l in open(
            os.path.join(self.root, "runs", "story-1", "journal.jsonl"))
            if l.strip()]
        receipt = render_receipt(records, "story-1")
        self.assertEqual(receipt["actions"], ["wrote report.txt"])
        self.assertEqual(len(receipt["refusals"]), 1)
        self.assertIn("verified", receipt["seal"])
        self.assertGreater(receipt["tokens"]["in"], 0)
        text = receipt_text(receipt)
        self.assertTrue(any("TRUST RECEIPT" in line for line in text))
        self.assertTrue(any("refused:" in line for line in text))


class TestSentences(unittest.TestCase):
    """M27-1: one honest sentence per decision source."""

    def _why(self, source, decision="deny", reason="denied"):
        return {"run_id": "r", "intent_id": "i", "decision": decision,
                "reason": reason,
                "intent": {"kind": "run_command",
                           "argv": ["curl", "x"]},
                "capabilities": {}, "source": source}

    def test_policy_rule_sentence(self):
        from story import sentence
        s = sentence(self._why({
            "type": "policy-rule", "pack": "strict", "rule_index": 0,
            "rule": {"decision": "deny",
                     "reason": "outbound curl is forbidden"}},
            reason="policy 'strict' rule 0: outbound curl is forbidden"))
        self.assertEqual(
            s, "The OS refused run_command curl x because the 'strict' "
               "policy says: outbound curl is forbidden.")

    def test_human_approval_sentence(self):
        from story import sentence
        s = sentence(self._why({"type": "monitor-default"},
                               decision="admit",
                               reason="human-approved"))
        self.assertEqual(s, "A human approved run_command curl x, "
                            "so the OS allowed it.")

    def test_missing_permission_sentence(self):
        from story import sentence
        s = sentence(self._why({"type": "monitor-default"},
                               reason="program 'curl' not in "
                                     "allow_commands"))
        self.assertIn("never granted permission", s)

    def test_sandbox_escape_sentence(self):
        from story import sentence
        s = sentence(self._why(
            {"type": "monitor-default"},
            reason="path traversal: '../../etc/escape'"))
        self.assertIn("outside its sandbox", s)


class TestReadableCLI(unittest.TestCase):
    """M27-2: harness story / receipt / explain."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        steps = os.path.join(self.tmp.name, "steps.json")
        with open(steps, "w") as f:
            json.dump([{"kind": "intent", "intent": CURL},
                       {"kind": "final", "answer": "done"}], f)
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "governed", "--run-id", "cli-story",
                "--steps-file", steps)

    def tearDown(self):
        self.tmp.cleanup()

    def test_story_command(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "story", "cli-story")
        self.assertEqual(code, 0)
        self.assertTrue(any("refused" in line
                            for line in payload["story"]))

    def test_receipt_command(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "receipt", "cli-story")
        self.assertEqual(code, 0)
        self.assertIn("verified", payload["seal"])
        self.assertTrue(any("TRUST RECEIPT" in line
                            for line in payload["text"]))

    def test_explain_command(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "explain", "cli-story", "intent-1")
        self.assertEqual(code, 0)
        self.assertEqual(payload["decision"], "deny")
        self.assertIn("never granted permission", payload["sentence"])

    def test_missing_run_is_usage_error(self):
        code, payload = run_cli("--json", "--root", self.root,
                                "story", "ghost")
        self.assertEqual(code, 1)
        self.assertIn("error", payload)


class TestProjectReport(unittest.TestCase):
    """M27-3: the digest a non-technical stakeholder reads."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        run_cli("--json", "--root", self.root, "init")
        steps = os.path.join(self.tmp.name, "steps.json")
        with open(steps, "w") as f:
            json.dump([{"kind": "intent", "intent": CURL},
                       {"kind": "final", "answer": "done"}], f)
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "one", "--run-id", "r1", "--steps-file", steps)
        run_cli("--json", "--root", self.root, "run", "submit",
                "--goal", "two", "--run-id", "r2", "--stub")

    def tearDown(self):
        self.tmp.cleanup()

    def test_report_counts_the_honest_things(self):
        code, payload = run_cli("--json", "--root", self.root, "report")
        self.assertEqual(code, 0)
        self.assertGreaterEqual(payload["runs"]["finished"], 2)
        self.assertGreaterEqual(len(payload["refusals"]), 1)
        self.assertIn("all journals verified", payload["seal"])
        self.assertGreater(payload["tokens"]["in"], 0)

    def test_report_counts_human_approvals(self):
        adir = os.path.join(self.root, "runs", "approvals")
        os.makedirs(adir, exist_ok=True)
        with open(os.path.join(adir, "rx.i1.ask.json"), "w") as f:
            json.dump({"run_id": "rx", "intent_id": "i1",
                       "intent": CURL, "reason": "ask"}, f)
        run_cli("--json", "--root", self.root, "approvals", "decide",
                "rx.i1.ask.json", "--approve")
        code, payload = run_cli("--json", "--root", self.root, "report")
        self.assertEqual(code, 0)
        self.assertGreaterEqual(payload["approvals"], 1)


if __name__ == "__main__":
    unittest.main()
