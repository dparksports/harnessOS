"""Shared metal-drive machinery: launch QEMU over TCP serial, feed
commands, capture the witness console, optionally kill mid-run (the
power cut). No clean shutdowns on the cut path — a hard process kill is
the honest simulation of power loss."""
import os
import socket
import subprocess
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QEMU = os.environ.get("QEMU_PATH_OVERRIDE") or os.path.join(
    os.path.expanduser("~"), "scoop", "apps", "qemu", "current",
    "qemu-system-i386.exe")
IMAGE = os.path.join(REPO, "metal", "target", "i686-unknown-none",
                     "release", "harnessos-metal")


def free_port():
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        return sk.getsockname()[1]


def _drain(sock, out, timeout):
    sock.settimeout(timeout)
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            out += chunk
    except (socket.timeout, ConnectionResetError, OSError):
        pass
    return out


def drive(commands, log_path, kill_after_command=None, timeout=30,
          cut_without_waiting=False):
    """Run the image; feed commands; capture everything. If
    kill_after_command=N, kill QEMU hard right after the Nth command
    (1-based) — the power cut. With cut_without_waiting the kill lands
    while the kernel is still handling that command (nothing is drained
    first), so a record may be torn exactly as flash would tear it;
    otherwise the command's reply is drained first and the cut finds the
    kernel idle. Returns (qemu_exit_code_or_None, text)."""
    port = free_port()
    qemu_err_path = log_path + ".qemu-stderr"
    qemu_err = open(qemu_err_path, "w")
    proc = subprocess.Popen(
        [QEMU, "-kernel", IMAGE, "-m", "128", "-display", "none",
         "-vga", "none", "-monitor", "none", "-no-reboot",
         "-serial", f"tcp:127.0.0.1:{port},server=on,wait=on",
         "-device", "isa-debug-exit,iobase=0x501"],
        stdout=subprocess.DEVNULL, stderr=qemu_err)
    qemu_err.close()
    out = b""
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        while b"READY" not in out:
            out += sock.recv(4096)
        for i, cmd in enumerate(commands):
            sock.sendall(cmd.encode() + b"\n")
            if kill_after_command is not None and i + 1 == kill_after_command:
                if not cut_without_waiting:
                    time.sleep(0.03)
                    out = _drain(sock, out, 0.4)
                else:
                    # take whatever has already reached the host; the
                    # rest was never durable
                    out = _drain(sock, out, 0.0)
                proc.kill()  # power cut: no shutdown, no flush, no exit code
                time.sleep(0.2)
                break
            time.sleep(0.03)
            out = _drain(sock, out, 0.4)
        if kill_after_command is None:
            out = _drain(sock, out, timeout)
        try:
            sock.close()
        except OSError:
            pass
    except (ConnectionResetError, OSError):
        pass
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    text = out.decode("utf-8", errors="replace")
    with open(log_path, "w", newline="") as f:
        f.write(text)
    code = proc.returncode if kill_after_command is None else None
    return code, text


def extract_journal(log_path):
    """JOURNAL lines as raw JSON strings (the durable record)."""
    with open(log_path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    return [line[len("JOURNAL "):] for line in text.split("\n")
            if line.startswith("JOURNAL ")]
