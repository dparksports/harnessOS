"""Broker-owned local Unix decision socket (issue #2).

Opt-in POSIX serving surface run by the resident broker (`harness watch
--socket /run/harnessos/broker.sock`). Preserves the single-writer
discipline: the broker stays the sole writer of decisions and journals,
while non-root desktop/operator peers call:

  - ``{"cmd": "LIST"}`` -> pending/decided approvals queue
  - ``{"cmd": "READ", "run_id": ..., "type": ..., "limit": 100}``
    -> safe read-only projection of system or run journal records
  - ``{"cmd": "DECIDE", "ask": "...", "approve": true|false}``
    -> writes the decision atomically and appends DECISION_HUMAN

Authentication is fail-closed via peer credentials (SO_PEERCRED on Linux,
LOCAL_PEERCRED on macOS/BSD). Peers must match ``allowed_uids`` or
``allowed_gids`` for LIST/READ. DECIDE additionally requires
``seat_checker(uid, pid)`` to return True whenever ``require_seat=True``
(the default on the CLI when ``--require-seat`` is passed; failing closed
if no seat checker is configured).

Not a network surface: AF_UNIX only, no TCP.
Not a second decision writer: executes the same approvals contract as
``harness approvals decide``.
"""

from datetime import datetime, timezone
import grp
import json
import os
import pwd
import socket
import struct
import sys
import threading

from ledger import Ledger
from protocol import DECISION_HUMAN

_MAX_REQUEST_BYTES = 16 * 1024


def _resolve_gids(groups):
    gids = set()
    for g in groups or ():
        if isinstance(g, int):
            gids.add(g)
        else:
            gids.add(grp.getgrnam(str(g)).gr_gid)
    return gids


def get_peer_credentials(conn):
    """Return (pid, uid, gids) for a connected AF_UNIX socket.

    Raises OSError/NotImplementedError when the OS cannot supply verified
    peer credentials (fail-closed: callers reject the request).
    """
    if hasattr(socket, "SO_PEERCRED"):
        raw = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                              struct.calcsize("3i"))
        pid, uid, gid = struct.unpack("3i", raw)
        gids = {gid}
        try:
            user = pwd.getpwuid(uid).pw_name
            for gr in grp.getgrall():
                if user in gr.gr_mem:
                    gids.add(gr.gr_gid)
        except KeyError:
            pass
        return pid, uid, gids

    if sys.platform == "darwin":
        # Darwin <sys/ucred.h>: SOL_LOCAL=0, LOCAL_PEERCRED=1, LOCAL_PEERPID=2
        sol_local = 0
        local_peercred = 1
        local_peerpid = 2
        # struct xucred: u32 cr_version, u32 cr_uid, i16 cr_ngroups,
        #                padding (2), u32 cr_groups[16]
        xucred_fmt = "<IIh2x16I"
        raw = conn.getsockopt(sol_local, local_peercred,
                              struct.calcsize(xucred_fmt))
        fields = struct.unpack(xucred_fmt, raw)
        uid = fields[1]
        ngroups = max(0, min(fields[2], 16))
        gids = set(fields[3:3 + ngroups])
        try:
            raw_pid = conn.getsockopt(sol_local, local_peerpid,
                                      struct.calcsize("i"))
            (pid,) = struct.unpack("i", raw_pid)
        except OSError:
            pid = -1
        return pid, uid, gids

    raise NotImplementedError(
        f"peer credential verification unsupported on {sys.platform}")


def _ask_files(runs_dir):
    adir = os.path.join(runs_dir, "approvals")
    if not os.path.isdir(adir):
        return []
    return [os.path.join(adir, n) for n in sorted(os.listdir(adir))
            if n.endswith(".ask.json")]


def _atomic_write_json(path, data):
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class BrokerSocketServer:
    """AF_UNIX JSON-lines server owned by the resident broker."""

    def __init__(self, runs_dir, socket_path, allowed_uids=None,
                 allowed_groups=None, require_seat=False, seat_checker=None,
                 socket_mode=0o660, peer_cred_fn=None):
        if not hasattr(socket, "AF_UNIX"):
            raise NotImplementedError(
                "AF_UNIX sockets are not supported on this platform")
        self.runs_dir = os.path.abspath(runs_dir)
        self.socket_path = os.path.abspath(socket_path)
        self.allowed_uids = (set(allowed_uids) if allowed_uids is not None
                             else {os.geteuid()})
        self.allowed_gids = _resolve_gids(allowed_groups)
        self.require_seat = bool(require_seat)
        self.seat_checker = seat_checker
        self.socket_mode = socket_mode
        self._peer_cred_fn = peer_cred_fn or get_peer_credentials
        self._sock = None
        self._thread = None
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def _authorized(self, uid, gids):
        if uid in self.allowed_uids:
            return True
        return bool(self.allowed_gids and (gids & self.allowed_gids))

    def _list_approvals(self):
        asks = []
        for path in _ask_files(self.runs_dir):
            with open(path, encoding="utf-8") as f:
                ask = json.load(f)
            asks.append({
                "file": os.path.basename(path),
                "run_id": ask["run_id"],
                "intent_id": ask.get("intent_id"),
                "kind": ask.get("intent", {}).get("kind"),
                "reason": ask.get("reason"),
                "decided": bool(ask.get("decision")),
                "approved": (ask.get("decision") or {}).get("approved"),
            })
        return {"ok": True, "approvals": asks,
                "pending": sum(1 for a in asks if not a["decided"])}

    def _read_journal(self, req):
        run_id = req.get("run_id")
        if run_id is not None:
            if (not isinstance(run_id, str) or not run_id
                    or os.sep in run_id or run_id in (".", "..")
                    or (os.altsep and os.altsep in run_id)):
                return {"ok": False, "error": f"invalid run_id: {run_id!r}"}
            path = os.path.join(self.runs_dir, run_id, "journal.jsonl")
        else:
            path = os.path.join(self.runs_dir, "system.journal.jsonl")
        if not os.path.isfile(path):
            return {"ok": False, "error": "journal not found"}
        ledger = Ledger(path, read_only=True).open()
        try:
            records = ledger.records
        finally:
            ledger.close()
        rec_type = req.get("type")
        if rec_type is not None:
            records = [r for r in records if r.get("type") == rec_type]
        limit = req.get("limit", 100)
        if not isinstance(limit, int) or limit < 1:
            return {"ok": False, "error": "limit must be a positive int"}
        records = records[-limit:]
        return {"ok": True, "records": records, "count": len(records)}

    def _decide(self, req, peer_pid, peer_uid):
        if self.require_seat:
            if self.seat_checker is None or not self.seat_checker(
                    peer_uid, peer_pid):
                return {"ok": False,
                        "error": "interactive seat required for DECIDE"}
        ask_name = req.get("ask")
        approve = req.get("approve")
        if not isinstance(ask_name, str) or not ask_name:
            return {"ok": False, "error": "missing ask identifier"}
        if not isinstance(approve, bool):
            return {"ok": False, "error": "approve must be a boolean"}
        with self._lock:
            matches = [p for p in _ask_files(self.runs_dir)
                       if ask_name in os.path.basename(p)]
            if len(matches) != 1:
                return {"ok": False,
                        "error": f"ask file {ask_name!r} not found or ambiguous"}
            path = matches[0]
            with open(path, encoding="utf-8") as f:
                ask = json.load(f)
            if ask.get("decision"):
                return {"ok": False,
                        "error": f"ask {ask_name!r} already decided"}
            ask["decision"] = {
                "approved": approve,
                "by": f"uid:{peer_uid}",
                "via": "broker_socket",
                "peer_pid": peer_pid,
                "at": datetime.now(timezone.utc).isoformat(),
            }
            _atomic_write_json(path, ask)
            journal = Ledger(os.path.join(self.runs_dir,
                                          "system.journal.jsonl"))
            journal.open()
            try:
                journal.append(DECISION_HUMAN, {
                    "ask_file": os.path.basename(path),
                    "run_id": ask["run_id"],
                    "intent_id": ask.get("intent_id"),
                    "claim_id": ask.get("claim_id"),
                    "approved": approve,
                    "via": "broker_socket",
                    "peer_uid": peer_uid,
                    "peer_pid": peer_pid,
                })
            finally:
                journal.close()
        return {"ok": True, "file": os.path.basename(path),
                "run_id": ask["run_id"], "approved": approve}

    def handle_request(self, req, peer_pid, peer_uid, peer_gids):
        if not self._authorized(peer_uid, peer_gids):
            return {"ok": False, "error": "unauthorized peer credentials"}
        if not isinstance(req, dict):
            return {"ok": False, "error": "request must be a JSON object"}
        cmd = str(req.get("cmd", "")).upper()
        if cmd == "LIST":
            return self._list_approvals()
        if cmd == "READ":
            return self._read_journal(req)
        if cmd == "DECIDE":
            return self._decide(req, peer_pid, peer_uid)
        return {"ok": False, "error": f"unknown command: {cmd!r}"}

    def _serve_conn(self, conn):
        try:
            pid, uid, gids = self._peer_cred_fn(conn)
        except Exception as e:
            self._send(conn, {"ok": False,
                              "error": f"peer auth failed: {type(e).__name__}"})
            return
        try:
            raw = conn.recv(_MAX_REQUEST_BYTES + 1)
        except OSError:
            return
        if not raw:
            return
        if len(raw) > _MAX_REQUEST_BYTES:
            self._send(conn, {"ok": False, "error": "request too large"})
            return
        line = raw.split(b"\n", 1)[0].strip()
        try:
            req = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send(conn, {"ok": False, "error": "invalid JSON request"})
            return
        resp = self.handle_request(req, pid, uid, gids)
        self._send(conn, resp)

    @staticmethod
    def _send(conn, payload):
        try:
            conn.sendall((json.dumps(payload, sort_keys=True) + "\n").encode(
                "utf-8"))
        except OSError:
            pass

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                if self._stop.is_set():
                    break
                continue
            with conn:
                conn.settimeout(5.0)
                self._serve_conn(conn)

    def start(self):
        parent = os.path.dirname(self.socket_path)
        os.makedirs(parent, exist_ok=True)
        if os.path.exists(self.socket_path):
            os.unlink(self.socket_path)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(self.socket_path)
        os.chmod(self.socket_path, self.socket_mode)
        sock.listen(16)
        sock.settimeout(0.2)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        return self

    def stop(self, timeout=5.0):
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
        if os.path.exists(self.socket_path):
            try:
                os.unlink(self.socket_path)
            except OSError:
                pass
