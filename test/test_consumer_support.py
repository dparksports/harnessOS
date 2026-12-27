"""Tests for consumer-support iterations (issues #2 and #3):

1. Read-only Ledger / Registry / RunManager (no O_RDWR, no O_CREAT,
   no torn-tail mutation, append refused).
2. Broker-owned AF_UNIX decision socket (peer auth, fail-closed seat
   check for DECIDE, atomic single-writer decision journaling, READ
   path validation, end-to-end socket round-trip).
3. Effector execution_context metadata and POSIX user/group plumbing.
"""

import json
import os
import socket
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from effector import Effector
from ledger import Ledger
from registry import Registry
from scheduler import RunManager


class TestReadOnlyLedger(unittest.TestCase):
    def test_missing_journal_is_not_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "does-not-exist", "system.journal.jsonl")
            led = Ledger(path, read_only=True).open()
            try:
                self.assertEqual(led.records, [])
                self.assertFalse(os.path.exists(path))
                self.assertFalse(os.path.exists(os.path.dirname(path)))
            finally:
                led.close()

    def test_append_refused_on_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "journal.jsonl")
            rw = Ledger(path).open()
            rw.append("run.started", {"run_id": "r1"})
            rw.close()

            ro = Ledger(path, read_only=True).open()
            try:
                self.assertEqual(len(ro.records), 1)
                with self.assertRaises(PermissionError):
                    ro.append("run.finished", {"run_id": "r1"})
            finally:
                ro.close()

    def test_torn_tail_is_not_truncated_on_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "journal.jsonl")
            rw = Ledger(path).open()
            rw.append("run.started", {"run_id": "r1"})
            rw.close()
            with open(path, "ab") as f:
                f.write(b'{"partial": true')
            before = open(path, "rb").read()

            ro = Ledger(path, read_only=True).open()
            try:
                self.assertEqual(len(ro.records), 1)
            finally:
                ro.close()
            self.assertEqual(open(path, "rb").read(), before)

    def test_read_only_manager_and_registry_do_not_create_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = os.path.join(tmp, "runs")
            mgr = RunManager(runs_dir, read_only=True)
            mgr.sysj.open().close()
            reg = mgr.registry
            reg._ensure_open()
            reg.close()
            self.assertFalse(os.path.exists(runs_dir))


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "AF_UNIX unavailable")
class TestBrokerSocket(unittest.TestCase):
    def _write_ask(self, runs_dir, name="r1.intent-1.ask.json",
                   run_id="r1", intent_id="intent-1"):
        adir = os.path.join(runs_dir, "approvals")
        os.makedirs(adir, exist_ok=True)
        path = os.path.join(adir, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "run_id": run_id,
                "intent_id": intent_id,
                "reason": "needs approval",
                "intent": {"kind": "run_command", "argv": ["echo", "hi"]},
            }, f)
        return path

    def _call(self, sock_path, payload):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(sock_path)
            s.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            data = s.recv(65536).decode("utf-8").strip()
            return json.loads(data)
        finally:
            s.close()

    def test_end_to_end_list_decide_read(self):
        from broker_socket import BrokerSocketServer
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = os.path.join(tmp, "runs")
            os.makedirs(runs_dir, exist_ok=True)
            self._write_ask(runs_dir)
            sock_path = os.path.join(tmp, "broker.sock")
            srv = BrokerSocketServer(
                runs_dir, sock_path,
                require_seat=True,
                seat_checker=lambda uid, pid: True,
            ).start()
            try:
                listed = self._call(sock_path, {"cmd": "LIST"})
                self.assertTrue(listed["ok"])
                self.assertEqual(listed["pending"], 1)

                decided = self._call(sock_path, {
                    "cmd": "DECIDE",
                    "ask": "r1.intent-1.ask.json",
                    "approve": True,
                })
                self.assertTrue(decided["ok"])
                self.assertTrue(decided["approved"])

                dup = self._call(sock_path, {
                    "cmd": "DECIDE",
                    "ask": "r1.intent-1.ask.json",
                    "approve": False,
                })
                self.assertFalse(dup["ok"])

                read = self._call(sock_path, {"cmd": "READ"})
                self.assertTrue(read["ok"])
                self.assertEqual(read["count"], 1)
                rec = read["records"][0]
                self.assertEqual(rec["type"], "decision.human")
                self.assertEqual(rec["payload"]["via"], "broker_socket")
                self.assertEqual(rec["payload"]["peer_uid"], os.geteuid())
            finally:
                srv.stop()

    def test_unauthorized_and_seat_fail_closed(self):
        from broker_socket import BrokerSocketServer
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = os.path.join(tmp, "runs")
            self._write_ask(runs_dir)
            sock_path = os.path.join(tmp, "broker.sock")
            srv = BrokerSocketServer(
                runs_dir, sock_path,
                allowed_uids={1000},
                allowed_groups=(),
                require_seat=True,
                seat_checker=None,
            )
            # Unauthorized uid/gids rejected
            denied = srv.handle_request({"cmd": "LIST"}, 123, 9999, set())
            self.assertFalse(denied["ok"])
            # Authorized for LIST
            allowed = srv.handle_request({"cmd": "LIST"}, 123, 1000, set())
            self.assertTrue(allowed["ok"])
            # DECIDE fails closed when require_seat=True and no seat_checker
            no_seat = srv.handle_request({
                "cmd": "DECIDE",
                "ask": "r1.intent-1.ask.json",
                "approve": True,
            }, 123, 1000, set())
            self.assertFalse(no_seat["ok"])
            # READ rejects path traversal
            trav = srv.handle_request({
                "cmd": "READ",
                "run_id": "../approvals",
            }, 123, 1000, set())
            self.assertFalse(trav["ok"])


class TestEffectorExecutionContext(unittest.TestCase):
    def test_run_command_records_execution_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            eff = Effector(tmp)
            receipt = eff.execute({
                "kind": "run_command",
                "argv": [sys.executable, "-c", "print('ok')"],
            }, "intent-1")
            self.assertEqual(receipt["exit_code"], 0)
            ctx = receipt["execution_context"]
            self.assertEqual(ctx["mode"], "direct")
            self.assertEqual(ctx["elevations"], [])
            if hasattr(os, "geteuid"):
                self.assertEqual(ctx["uid"], os.geteuid())
                self.assertEqual(ctx["gid"], os.getegid())

    @unittest.skipIf(os.name == "nt", "POSIX user/group kwargs")
    def test_broker_user_group_passed_to_popen(self):
        with tempfile.TemporaryDirectory() as tmp:
            eff = Effector(
                tmp, run_as_user="nobody", run_as_group="nogroup",
                execution_mode="broker")
            fake_proc = mock.MagicMock()
            fake_proc.communicate.return_value = (b"hi\n", b"")
            fake_proc.returncode = 0
            with mock.patch("effector.subprocess.Popen",
                            return_value=fake_proc) as popen:
                receipt = eff.execute({
                    "kind": "run_command",
                    "argv": ["echo", "hi"],
                }, "intent-2")
            _, kwargs = popen.call_args
            self.assertEqual(kwargs["user"], "nobody")
            self.assertEqual(kwargs["group"], "nogroup")
            ctx = receipt["execution_context"]
            self.assertEqual(ctx["mode"], "broker")
            self.assertEqual(ctx["run_as_user"], "nobody")
            self.assertEqual(ctx["run_as_group"], "nogroup")
            self.assertEqual(ctx["elevations"], [])


if __name__ == "__main__":
    unittest.main()
