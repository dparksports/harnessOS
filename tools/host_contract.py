"""The bare-metal kernel's pure contract, checked against Python on any host.

tools/oracle.py proves the metal image against Python byte for byte — but
it needs the dev rig: nightly Rust with build-std, and QEMU. This needs
neither. Stable cargo compiles the kernel's OWN journal.rs, monitor.rs and
sha256.rs (by path, verbatim) into metal/host-check, and this script has
that binary write records and decide paths; every answer is compared with
what src/ledger.py, src/protocol.py and src/monitor.py produce.

What it covers: the canonical-JSON writer (`Canon::jstr`, the record
line) and the write_file path decision — including the record-size
boundary, where the kernel must refuse rather than truncate. What it
does not: main.rs itself (the serial boot path; its `hex32` and FINAL
emitter are mirrored in the host crate) and anything that needs the
i686 image. Those stay with the QEMU oracle.

usage: python tools/host_contract.py [--target-dir DIR]
Run it from anywhere; cargo is invoked from the repository root, because
metal/.cargo/config.toml names the bare-metal target and cargo reads
config from the working directory. Exit 0 = the contract holds.
"""
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from ledger import Ledger, LogicalClock                 # noqa: E402
from monitor import _path_error                         # noqa: E402

BASE_MS = 1_760_000_000_000      # metal/src/main.rs BASE_SECS, in ms
RUN_ID = "metal"
LINE_LIMIT = 1024                # the kernel's fixed record line

# text a proposer actually sends: quotes, backslashes, control characters,
# DEL, and non-ASCII — the first live session's final answer held a
# typographic dash, and the old writer stopped there, mid-string
ANSWERS = [
    "done: the monitor works on metal",
    "done — the monitor’s decisions hold on metal ✓",
    'he said "hi" and left \\ a note',
    "line\nbreak\ttab\x08back\x0cform\x0dreturn",
    "controls:\x00\x01\x0b\x0e\x0f\x1f then \x7f DEL",
    "café naïve résumé — überflüssig",
    "日本語のテキスト · 한국어 · Ελληνικά · Русский",
    "emoji: 🔥 ✓ 🧪 — a 4-byte code point",
    "combining: e\u0301 and a\u0345, nul-free but odd",
    "line\u2028separator\u2029and\u00a0nbsp",
    "two  \t spaces  and   trailing ",
    "",
]
PATHS = [
    "", "note.txt", "a/b/c.txt", "a\\b.txt", "sp ace.txt", ".hidden", "...",
    "a[0].txt", "a{b}.txt", "a@b+c-d_e.txt", "x" * 512,
    "../escape.txt", "/etc/passwd", "a//b", "a/./b", "a/../b", "a\\..\\b",
    "a/", "\\\\server\\share",
    "notes~1.txt", "50%.txt", "a:b.txt", "a;b", "tab\tname", "x\n",
    "x\x00y", "a&b|c", "café.txt", "note\u2024txt",
    "\u00e9" * 300,            # 600 bytes, 300 characters: not "too long"
    "x" * 513, "\u00e9" * 513,  # too long by characters, by both counts
]


def _answers():
    """ANSWERS plus records sized to sit either side of the line limit."""
    extra = list(ANSWERS)
    for text in ("a", "é", "—", "\\"):
        overhead = _line_len("")
        unit = len(text.encode("utf-8")) if text != "\\" else 2
        for target in (LINE_LIMIT - 1, LINE_LIMIT, LINE_LIMIT + 1,
                       LINE_LIMIT * 2):
            room = target - overhead
            if room >= 0:
                extra.append(text * max(room // unit, 0))
    return extra


def _line_len(answer):
    with tempfile.TemporaryDirectory() as tmp:
        led = Ledger(os.path.join(tmp, "j.jsonl"),
                     clock=LogicalClock(BASE_MS)).open()
        led.append("run.finished", {"answer": answer, "run_id": RUN_ID})
        led.close()
        with open(os.path.join(tmp, "j.jsonl"), "rb") as f:
            return len(f.read().rstrip(b"\n"))


def python_records(answers):
    """What the Python ledger writes for the same FINAL records."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "j.jsonl")
        led = Ledger(path, clock=LogicalClock(BASE_MS)).open()
        records = [led.append("run.finished",
                              {"answer": a, "run_id": RUN_ID})
                   for a in answers]
        led.close()
        with open(path, "rb") as f:
            lines = [line for line in f.read().split(b"\n") if line]
    return records, lines


def run(cargo, target_dir=None, verbose=True):
    manifest = os.path.join(REPO, "metal", "host-check", "Cargo.toml")
    if target_dir is None:
        target_dir = os.path.join(REPO, "metal", "host-check", "target")
    build = [cargo, "build", "--release", "--manifest-path", manifest,
             "--target-dir", target_dir]
    done = subprocess.run(build, cwd=REPO, capture_output=True, text=True)
    if done.returncode != 0:
        print(done.stdout[-2000:] + done.stderr[-4000:])
        return {"built": False, "checked": 0, "mismatches": ["build failed"]}
    binary = os.path.join(
        target_dir, "release",
        "harnessos-metal-host-check.exe" if os.name == "nt"
        else "harnessos-metal-host-check")
    answers = _answers()
    records, lines = python_records(answers)
    requests = []
    expected = []
    for record, line, answer in zip(records, lines, answers):
        requests.append("J\t%s\t%s\t%s" % (
            record["seq"], record["prev"], answer.encode("utf-8").hex()))
        # the kernel refuses what does not fit (n = 0) and never truncates
        fits = len(line) <= LINE_LIMIT
        expected.append(("J", len(line) if fits else 0,
                         line if fits else b""))
    for path in PATHS:
        requests.append("P\t" + path.encode("utf-8").hex())
        expected.append(("P", _path_error(path) or "-"))
    with tempfile.TemporaryDirectory() as tmp:
        req = os.path.join(tmp, "requests.txt")
        ans = os.path.join(tmp, "answers.txt")
        with open(req, "w", encoding="utf-8") as f:
            f.write("\n".join(requests) + "\n")
        done = subprocess.run([binary, req, ans], capture_output=True,
                              text=True, timeout=60)
        if done.returncode != 0:
            # a kernel that panics on a record is the finding, not a
            # traceback in the checker (the metal's panic handler halts)
            where = [ln.strip() for ln in done.stderr.splitlines()
                     if "panicked at" in ln or ln.startswith("range ")
                     or "out of range" in ln or "index out of bounds" in ln]
            return {"built": True, "checked": 0,
                    "records": len(answers), "paths": len(PATHS),
                    "refused": 0, "chain_error": "", "cargo_version": "",
                    "mismatches": ["the kernel binary CRASHED on these "
                                   "inputs: " + " | ".join(where)[:300]]}
        with open(ans, encoding="utf-8") as f:
            got = f.read().split("\n")
    mismatches = []
    for i, (want, reply) in enumerate(zip(expected, got)):
        fields = reply.split("\t")
        if want[0] == "J":
            n, body = int(fields[1]), bytes.fromhex(fields[2]) if fields[2] else b""
            ok = n == want[1] and body == want[2]
            shown = (f"record {i}: answer {answers[i][:24]!r}… -> "
                     f"n={n} (Python: {want[1]})"
                     + ("" if ok or not body or not want[2] else
                        f"; bytes differ: {body[:48]!r} vs {want[2][:48]!r}"))
        else:
            reason = bytes.fromhex(fields[1]).decode("utf-8") \
                if fields[1] else "-"
            ok = reason == want[1]
            shown = (f"path {PATHS[i - len(answers)]!r}: kernel says "
                     f"{reason!r}, Python {want[1]!r}")
        if not ok:
            mismatches.append(shown)
    # the records that fit must also chain under the Python ledger. A
    # refused record leaves a gap in the numbering by design, so the
    # chain is verified over the run before the first refusal.
    whole = []
    for got_line, want in zip(got, expected):
        if want[0] != "J":
            break
        if want[1] == 0:
            break
        whole.append(bytes.fromhex(got_line.split("\t")[2]))
    chain_error = ""
    try:
        from ledger import verify_chain
        import json
        verify_chain([json.loads(line) for line in whole])
    except Exception as e:  # noqa: BLE001 — reported below
        chain_error = str(e)
    return {"built": True, "checked": len(expected),
            "records": len(answers), "paths": len(PATHS),
            "refused": sum(1 for w in expected if w[0] == "J" and w[1] == 0),
            "mismatches": mismatches, "chain_error": chain_error,
            "cargo_version": _version(cargo)}


def _version(cargo):
    done = subprocess.run([cargo, "--version"], capture_output=True,
                          text=True)
    return done.stdout.strip() or done.stderr.strip()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    target_dir = None
    if "--target-dir" in argv:
        target_dir = argv[argv.index("--target-dir") + 1]
    cargo = shutil.which("cargo") or os.path.expanduser(
        "~/.cargo/bin/cargo" + (".exe" if os.name == "nt" else ""))
    if not os.path.exists(cargo) and not shutil.which("cargo"):
        print("HOST CONTRACT: SKIPPED — no cargo on this host")
        return 0
    report = run(cargo, target_dir)
    if not report["built"]:
        print("HOST CONTRACT: FAIL — the host check did not build")
        return 1
    for line in report["mismatches"][:12]:
        print("  MISMATCH:", line)
    if report["chain_error"]:
        print("  MISMATCH: the kernel's records are not a chain under "
              f"Python: {report['chain_error']}")
    ok = not report["mismatches"] and not report["chain_error"]
    counted = (f"{report['records']} records and {report['paths']} paths "
               f"agree with Python ({report['refused']} over-long records "
               f"refused, none truncated)")
    if not ok:
        counted = (f"{len(report['mismatches']) + bool(report['chain_error'])}"
                   f" mismatch(es) over {report['records']} records and "
                   f"{report['paths']} paths")
    print(f"HOST CONTRACT: {'PASS' if ok else 'FAIL'} — {counted}; "
          f"{report['cargo_version']}")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
