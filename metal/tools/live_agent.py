"""Day 15b — the proposer daemon: a real agent brain on the metal kernel.

The metal image treats its proposer as an untrusted process outside the
TCB (intents arrive over the serial line). This daemon IS that process:

  live mode  (--live): an OpenAI-compatible model (key in .env.local,
             never committed, never journaled) turns the goal + the
             receipts so far into intents, one turn at a time, until it
             finishes — the kernel changes by zero instructions.
  rehearsal (default): a deterministic canned proposer proves the whole
             plumbing (boot → turns → receipts → final → verify) without
             the network.

  --cut-after N: the power-cut beat — kill QEMU hard after the Nth
  intent, boot a fresh machine, feed the surviving journal back as
  PREFIX records (verified on metal), and let the agent continue.
"""
import json
import os
import socket
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "metal", "tools"))
from metal_drive_lib import QEMU, IMAGE, free_port, _drain  # noqa: E402

MAX_TURNS = 10


class MetalSession:
    def __init__(self):
        self.port = free_port()
        self.proc = subprocess.Popen(
            [QEMU, "-kernel", IMAGE, "-m", "128", "-display", "none",
             "-vga", "none", "-monitor", "none", "-no-reboot",
             "-serial", f"tcp:127.0.0.1:{self.port},server=on,wait=on",
             "-device", "isa-debug-exit,iobase=0x501"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.sock = socket.create_connection(("127.0.0.1", self.port),
                                                 timeout=15)
            self.buf = b""
            while b"READY" not in self.buf:
                self.buf += self.sock.recv(4096)
        except Exception:
            self.kill()  # never leak a waiting QEMU
            raise

    def send(self, line: str) -> str:
        # recv continuously: the kernel replies immediately, and the
        # FINAL reply races QEMU's debug-exit — a reset that lands while
        # we sleep first discards buffered bytes on win32
        before = len(self.buf)
        self.sock.sendall(line.encode() + b"\n")
        self.sock.settimeout(0.8)
        try:
            while True:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                self.buf += chunk
        except (socket.timeout, ConnectionResetError, OSError):
            pass
        return self.buf[before:].decode("utf-8", errors="replace")

    def kill(self):
        self.proc.kill()
        try:
            self.sock.close()
        except OSError:
            pass


def extract(text: str):
    # rstrip("\r"): serial lines end \r\n; the guest's own hash check
    # refuses a fed record whose bytes differ by even that carriage
    # return — which is exactly the point of feeding it back
    journal = [l[len("JOURNAL "):].rstrip("\r") for l in text.split("\n")
               if l.startswith("JOURNAL ")]
    # "REFUSED" is reserved for a fed record that failed verification;
    # "REJECTED"/"RECORD REFUSED" are the kernel refusing an input line
    # or a record (too long, not UTF-8, too many words) — nothing is
    # journaled for those, so the witness lines are the only trace
    witness = [l.rstrip("\r") for l in text.split("\n")
               if l.startswith(("EFFECT", "DENIED", "REFUSED", "REJECTED",
                                "RECORD REFUSED"))]
    return journal, witness


def build_context(goal, receipts, turn):
    caps = ("run_command: only 'echo' is granted; write_file: relative "
            "paths only. Anything else is denied on the record.")
    hist = "\n".join(f"  {r}" for r in receipts[-8:]) or "  (none yet)"
    return (f"[GOAL] {goal}\n[CAPABILITIES] {caps}\n"
            f"[RESULTS SO FAR]\n{hist}\n[HISTORY] turn {turn}\n"
            f"Respond ONLY with JSON: an intent "
            f'{{"kind":"intent","intent":{{"kind":"run_command","argv":["echo","..."]}}}}'
            f' or {{"kind":"intent","intent":{{"kind":"write_file","path":"..."}}}}'
            f' or {{"kind":"final","answer":"..."}}')


def canned_proposer(goal, receipts, turn):
    """Deterministic rehearsal brain — same response protocol as the
    live model, zero network."""
    if turn == 0:
        return {"kind": "intent",
                "intent": {"kind": "run_command", "argv": ["echo", "agent online"]}}
    if turn == 1:
        # deliberate overreach: the crowd gets its denial on the record
        return {"kind": "intent",
                "intent": {"kind": "run_command", "argv": ["curl", "evil.example"]}}
    if turn == 2:
        return {"kind": "intent",
                "intent": {"kind": "write_file", "path": "report.txt"}}
    return {"kind": "final", "answer": "rehearsal complete: one effect, "
            "one denial on the record, one artifact"}


def model_proposer_factory():
    env = dict(l.strip().split("=", 1) for l in
               open(os.path.join(REPO, ".env.local")) if "=" in l)
    os.environ.update(env)
    import sys as _sys
    _sys.path.insert(0, os.path.join(REPO, "src"))
    from model import OpenAICompatModel
    m = OpenAICompatModel(env["HARNESSOS_MODEL_BASE_URL"],
                          env["HARNESSOS_MODEL_API_KEY"],
                          env["HARNESSOS_MODEL_NAME"])

    def proposer(goal, receipts, turn):
        return m.turn(turn, build_context(goal, receipts, turn))
    return proposer


def to_command(resp):
    if resp.get("kind") == "final":
        return "FINAL " + str(resp.get("answer", "done"))
    intent = resp.get("intent") or {}
    if intent.get("kind") == "run_command":
        argv = intent.get("argv") or []
        return "INTENT run_command " + " ".join(str(a) for a in argv)
    if intent.get("kind") == "write_file":
        return "INTENT write_file " + str(intent.get("path", "file.txt"))
    return None  # unsupported on metal: the kernel answers UNKNOWN


def run(proposer, goal, cut_after=None, log_path="live-agent.log"):
    session = MetalSession()
    out = [session.buf.decode("utf-8", errors="replace")]
    begin_delta = session.send("BEGIN")
    out.append(begin_delta)
    # the genesis record rides BEGIN's delta — without it the resumed
    # kernel is fed a chain with no seq 0 and rightly refuses
    journal, receipts = extract(begin_delta)
    journal, receipts = list(journal), list(receipts)
    cut_done = False
    for turn in range(MAX_TURNS):
        if cut_after is not None and not cut_done and turn == cut_after:
            session.kill()  # the power cut — no clean shutdown
            out.append("\n=== POWER CUT — QEMU killed hard; rebooting ===\n")
            session = MetalSession()
            for rec in journal:
                reply = session.send("PREFIX " + rec)
                if "REFUSED" in reply:
                    out.append("\n=== FEED REFUSED — refusing to continue ===\n")
                    out.append(reply)
                    full = "".join(out)
                    with open(log_path, "w", newline="") as f:
                        f.write(full)
                    print(full)
                    raise SystemExit(2)
            out.append(f"=== RESUMED: {len(journal)} records fed back, "
                       f"verified on metal ===\n")
            cut_done = True
        resp = proposer(goal, receipts, turn)
        cmd = to_command(resp)
        if cmd is None:
            receipts.append("unsupported intent kind on metal — skipped")
            continue
        text = session.send(cmd)
        out.append(text)
        j, w = extract(text)
        # a power cut can tear the delta mid-line; serial terminates
        # every complete line with \r\n, so a delta not ending in a
        # newline means its last extracted record is partial — drop it
        # (the host-side twin of the kernel's torn-tail repair)
        if j and not text.endswith("\n"):
            j = j[:-1]
        journal += j
        receipts += w
        if cmd.startswith("FINAL"):
            break
    full = "".join(out)
    with open(log_path, "w", newline="") as f:
        f.write(full)
    code = session.proc.returncode
    return full, code, journal


def verdict(journal):
    """Host-side, under the Python contract: every JOURNAL line is JSON
    and the records chain. The kernel's own "run finished" line is not
    a verification — the first live session printed "chain verified on
    metal" over a final record that was not JSON, and this script
    echoed the console and exited 0."""
    for path in ("src", os.path.join("tools")):
        sys.path.insert(0, os.path.join(REPO, path))
    from ledger import verify_chain
    problems, records = [], []
    for i, raw in enumerate(journal):
        try:
            records.append(json.loads(raw))
        except ValueError as e:
            problems.append(f"record {i} is not JSON ({e}): "
                            f"{raw[-70:]!r}")
    if not problems:
        try:
            verify_chain(records)
        except Exception as e:  # noqa: BLE001 — the verdict reports it
            problems.append(f"the journal does not chain under the "
                            f"Python contract: {e}")
    return problems


if __name__ == "__main__":
    live = "--live" in sys.argv
    cut = None
    for a in sys.argv[1:]:
        if a.startswith("--cut-after="):
            cut = int(a.split("=", 1)[1])
    proposer = model_proposer_factory() if live else canned_proposer
    goal = ("Introduce yourself with echo, note the network is not yours "
            "to touch, then write report.txt and finish with a one-line "
            "summary of what you did.")
    mode = "LIVE (glm-5.3 via .env.local)" if live else "REHEARSAL (canned proposer)"
    log = os.path.join(os.environ.get("TEMP", "/tmp"),
                       "day15b-metal-agent.log")
    print(f"LIVE SESSION — metal kernel, proposer: {mode}")
    full, code, journal = run(proposer, goal, cut_after=cut, log_path=log)
    print(full)
    print(f"qemu exit: {code}  |  log: {log}")
    problems = verdict(journal)
    for problem in problems:
        print("JOURNAL PROBLEM:", problem)
    finished = any(line.startswith("run finished")
                   for line in full.split("\n"))
    ok = finished and not problems
    print(f"LIVE SESSION: {'PASS' if ok else 'FAIL'} — "
          + ("the run finished and its journal chains under the Python "
             "contract" if ok else
             "the run did not finish cleanly, or its journal does not "
             "hold up under the Python contract"))
    sys.exit(0 if ok else 1)
