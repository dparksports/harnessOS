"""Append-only hash-chained journal. Frozen contract: SPEC.md.

Durability (SPEC v1): an append that returns is durable (fsync before
return). Durability (SPEC v3, edge profile): a ledger opened with
durability="window" batches fsyncs — records are durable within window_ms,
and any append(sync=True) flushes everything before it returns. The
unsynced tail of a window ledger is expected to be lost on power cut; the
torn-tail repair on open is the normal path, not an anomaly.

open() tolerates a torn trailing line (crash mid-write) by truncating to the
last good offset, then verifies the chain — an invalid journal is never
appended to.

Portability (SPEC v3): the cross-process lock is flock where fcntl exists
(advisory: bystander readers are never blocked) and a win32 byte-range lock
on a mutex byte past EOF otherwise (those locks are mandatory, so the byte
must not overlap record data). The in-process threading.Lock serializes
threads; the file lock serializes processes.

Reading is as guarded as writing (review fix): the file is only ever read
— at open, at reload, at a cross-writer append — under the file lock, and
to EOF. A sibling writer's half-written record read without the lock used
to be mistaken for a torn tail and truncated away; a blank line in the
middle of the file silently ended the load while later records stayed on
disk, so the next append was numbered against a truncated view.
"""

import hashlib
import json
import os
import threading
import time
from datetime import datetime, timezone

import replay
from protocol import (GENESIS_PREV, JOURNAL_SNAPSHOT, PROTOCOL_VERSION,
                      RUN_FINISHED, redact, record_hash, validate_record)

_READ_CHUNK = 1 << 20

try:
    import fcntl

    def _lock_fd(fd, shared: bool = False) -> None:
        fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)

    def _unlock_fd(fd) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)
except ImportError:  # win32: byte-range lock — see module docstring
    import msvcrt

    # POSIX flock is ADVISORY — bystander readers are never blocked.
    # win32 byte-range locks are MANDATORY, so the mutex byte lives
    # beyond EOF: writers contend on it, readers of [0, size) never
    # touch it. (Journals are compacted long before 1 GiB; even past
    # it, the lock stays a correct mutex — only that byte is guarded.)
    _LOCK_BYTE = 0x4000_0000

    def _lock_fd(fd, shared: bool = False) -> None:
        if shared:
            return
        os.lseek(fd, _LOCK_BYTE, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)

    def _unlock_fd(fd) -> None:
        os.lseek(fd, _LOCK_BYTE, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


class ChainError(Exception):
    """Journal integrity violation; carries the offending seq."""


class LogicalClock:
    """Deterministic clock for canned runs: base epoch + seq*1000 ms.

    Bind to a ledger after open so ts is derived from the record's seq;
    falls back to an internal counter when unbound.
    """

    def __init__(self, base_ms: int):
        self.base_ms = base_ms
        self._ledger = None
        self._n = 0

    def bind(self, ledger) -> None:
        self._ledger = ledger

    def __call__(self) -> str:
        if self._ledger is not None:
            n = len(self._ledger.records)
        else:
            n = self._n
            self._n += 1
        return datetime.fromtimestamp(
            self.base_ms / 1000.0 + n, tz=timezone.utc
        ).isoformat()


def wall_clock() -> str:
    return datetime.now(timezone.utc).isoformat()


class Ledger:
    def __init__(self, path: str, clock=None, durability: str = "fsync",
                 window_ms: float = 50.0, read_only: bool = False):
        self.path = path
        self.clock = clock or wall_clock
        self.read_only = bool(read_only)
        self.fd = None
        self.records = []
        self._known_size = 0
        if durability not in ("fsync", "window"):
            raise ValueError(f"unknown durability mode: {durability!r}")
        self._durability = durability
        self._window_ms = float(window_ms)
        self._unsynced = 0     # appends written but not yet fsynced
        self._last_sync = time.monotonic()
        # Internal serialization: open/reload/append race each other when
        # several threads share one Ledger (lazy open from readers while a
        # writer appends). Without this, a concurrent _load duplicates or
        # drops records from the in-memory view and the chain diverges
        # from the file.
        self._lock = threading.Lock()

    def open(self) -> "Ledger":
        with self._lock:
            return self._open_locked()

    def _open_locked(self) -> "Ledger":
        if self.fd is not None:
            return self
        if self.read_only:
            flags = os.O_RDONLY
            if hasattr(os, "O_BINARY"):
                flags |= os.O_BINARY
            try:
                self.fd = os.open(self.path, flags)
            except FileNotFoundError:
                self.records = []
                self._known_size = 0
                return self
            try:
                _lock_fd(self.fd, shared=True)
                try:
                    self._load()
                finally:
                    _unlock_fd(self.fd)
            except BaseException:
                os.close(self.fd)
                self.fd = None
                raise
            return self
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        # O_APPEND is load-bearing: multiple Ledger instances (and
        # processes) share one journal file — every write must
        # atomically land at EOF, never at a stale fd offset (which
        # would overwrite sibling records).
        # O_BINARY (win32) is load-bearing too: without it the CRT
        # translates \n -> \r\n on write and \r\n -> \n on read, so
        # byte offsets in _load diverge from the file and the chain
        # breaks. Found by running the suite on win32 (M51) — the
        # fcntl import had always crashed before this path could run.
        flags = os.O_RDWR | os.O_CREAT | os.O_APPEND
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        self.fd = os.open(self.path, flags, 0o644)
        try:
            _lock_fd(self.fd, shared=self.read_only)
            try:
                self._load()
            finally:
                _unlock_fd(self.fd)
        except BaseException:
            # a failed open leaks no descriptor — on win32 a leaked
            # fd blocks file deletion; everywhere it holds a lock
            os.close(self.fd)
            self.fd = None
            raise
        return self

    def reload(self) -> "Ledger":
        """Re-read records from disk. Required before appending when other
        Ledger instances (or processes) may have appended — seq/prev must be
        derived from the file, never from a stale in-memory view."""
        with self._lock:
            if self.fd is None:
                return self
            _lock_fd(self.fd, shared=self.read_only)
            try:
                self._load()
            finally:
                _unlock_fd(self.fd)
        return self

    def close(self) -> None:
        with self._lock:
            if self.fd is not None:
                if not self.read_only and self._unsynced:
                    os.fsync(self.fd)
                    self._unsynced = 0
                os.close(self.fd)
                self.fd = None
                # records stay readable after close: the scheduler
                # inspects a run's journal after the agent closes it

    def flush(self) -> int:
        """Make every appended record durable. Returns the durable seq + 1.
        Under durability="fsync" this is a no-op (already durable); under
        "window" it is the explicit boundary an operator or a fencing
        commit calls before trusting the journal."""
        with self._lock:
            if self.read_only:
                return len(self.records)
            if self.fd is not None and self._unsynced:
                os.fsync(self.fd)
                self._unsynced = 0
                self._last_sync = time.monotonic()
            return len(self.records)

    @property
    def cursor(self) -> int:
        """Resume cursor: number of durable records."""
        return len(self.records)

    @property
    def durable_seq(self) -> int:
        """Number of records guaranteed durable (the edge-profile resume
        cursor: anything past this may be lost to a power cut)."""
        with self._lock:
            return len(self.records) - self._unsynced

    def append(self, type: str, payload: dict, sync: bool = False) -> dict:
        with self._lock:
            if self.read_only:
                raise PermissionError("cannot append to a read-only ledger")
            if self.fd is None:
                raise ValueError("ledger is not open")
            # M22-4: secret-shaped strings are redacted on write, so the
            # journal — the system of record — can never hold a credential
            payload = redact(payload)
            # M29-3: cross-writer correctness. The advisory lock
            # serializes appends across processes; the size check makes a
            # stale in-memory view impossible — if anyone else extended
            # the file, seq/prev are re-derived from disk first.
            _lock_fd(self.fd)
            try:
                size = os.fstat(self.fd).st_size
                if size != self._known_size:
                    if self._unsynced:
                        # our own appends are written but not durable, and
                        # _load() rebuilds the unsynced count from the
                        # file: flush first, or they would count as
                        # durable without ever having been fsynced
                        os.fsync(self.fd)
                        self._unsynced = 0
                        self._last_sync = time.monotonic()
                    self._load()
                record = {
                    "v": PROTOCOL_VERSION,
                    "seq": len(self.records),
                    "ts": self.clock(),
                    "type": type,
                    "payload": payload,
                    "prev": self.records[-1]["hash"] if self.records
                    else GENESIS_PREV,
                }
                record["hash"] = record_hash(record)
                line = json.dumps(record, sort_keys=True,
                                  separators=(",", ":"),
                                  ensure_ascii=False) + "\n"

                # write-all: a short write must never silently truncate a
                # record — the torn-tail repair assumes whole missing lines
                data = memoryview(line.encode("utf-8"))
                while data:
                    written = os.write(self.fd, data)
                    data = data[written:]
                self.records.append(record)
                self._known_size = os.fstat(self.fd).st_size
                self._unsynced += 1
                # Durability policy: fsync mode keeps the v1 invariant
                # (every append durable on return); window mode batches —
                # sync=True (a fencing commit) or an expired window
                # flushes everything pending, including earlier appends.
                if sync or self._durability == "fsync" or (
                        self._durability == "window" and
                        time.monotonic() - self._last_sync >= self._window_ms):
                    os.fsync(self.fd)
                    self._unsynced = 0
                    self._last_sync = time.monotonic()
            finally:
                _unlock_fd(self.fd)
            return record

    def _load(self) -> None:
        """Parse the file into self.records. The caller holds self._lock
        and the file lock. Always rebuilds the list from scratch, so
        concurrent open() calls converge on the same view instead of
        duplicating records."""
        self.records = []
        os.lseek(self.fd, 0, os.SEEK_SET)  # reads always start at byte 0
        # read to EOF in a loop: one os.read() may return less than the
        # file (short read), and a short read used to be repaired as if
        # it were a torn tail — truncating records that were all there
        chunks = []
        while True:
            chunk = os.read(self.fd, _READ_CHUNK)
            if not chunk:
                break
            chunks.append(chunk)
        data = b"".join(chunks)
        size = len(data)
        self._unsynced = 0
        self._last_sync = time.monotonic()
        if not data:
            self._known_size = 0
            return
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            # torn mid-codepoint: journals are ensure_ascii=false, so a
            # cut inside a multi-byte character is a NORMAL torn tail
            # (found by the M51 byte-granularity power-cut trials).
            # Repair to the last full line; verify_chain judges the rest.
            last_nl = data.rfind(b"\n")
            keep = last_nl + 1 if last_nl >= 0 else 0
            if not self.read_only:
                os.ftruncate(self.fd, keep)
                os.fsync(self.fd)
            data = data[:keep]
            size = keep
            text = data.decode("utf-8")
            action = "skipped" if self.read_only else "truncated"
            print(f"[ledger] warning: {action} torn tail at offset "
                  f"{keep} (partial codepoint)", file=os.sys.stderr)
        offset = 0
        lines = text.split("\n")
        torn = False
        for index, line in enumerate(lines):
            if line == "":
                if index == len(lines) - 1:
                    break  # the file's final newline: a clean end
                # anything between two records is corruption, not a torn
                # tail: stop here and the next append would have been
                # chained onto a partial view of the journal
                raise ChainError(f"blank line in journal at offset {offset}")
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError("record is not an object")
            except (json.JSONDecodeError, ValueError) as e:
                if offset + len(line.encode("utf-8")) >= size:
                    # torn tail: crash mid-write; truncate to last good
                    if not self.read_only:
                        os.ftruncate(self.fd, offset)
                        os.fsync(self.fd)
                    size = offset
                    torn = True
                    action = "skipped" if self.read_only else "truncated"
                    print(f"[ledger] warning: {action} torn tail at "
                          f"offset {offset}", file=os.sys.stderr)
                    break
                raise ChainError(
                    f"corrupt journal line at offset {offset}: {e}") from e
            self.records.append(record)
            offset += len(line.encode("utf-8")) + 1
        if not torn and not data.endswith(b"\n"):
            # the last record is whole but its newline never landed: add
            # it, or the next append would be written onto the same line
            if not self.read_only:
                os.write(self.fd, b"\n")
                os.fsync(self.fd)
                size += 1
                print("[ledger] warning: terminated an unterminated final "
                      "record", file=os.sys.stderr)
        self._known_size = size
        verify_chain(self.records)

    @staticmethod
    def verify_file(path: str) -> None:
        """Verify the live chain AND every archive a snapshot record names
        (missing or altered archives are a ChainError: the snapshot binds
        each one by digest)."""
        read_history(path)  # raises on a missing or altered archive
        verify_chain(_read_live(path))


def verify_chain(records) -> None:
    prev = GENESIS_PREV
    for i, rec in enumerate(records):
        try:
            validate_record(rec)
        except ValueError as e:
            raise ChainError(f"envelope violation at seq {i}: {e}")
        if rec["seq"] != i:
            raise ChainError(f"bad seq numbering at {i}: got {rec['seq']}")
        if rec["prev"] != prev:
            raise ChainError(f"broken prev link at seq {i}")
        if record_hash(rec) != rec["hash"]:
            raise ChainError(f"hash mismatch at seq {i}")
        prev = rec["hash"]


def journal_at_rest(path: str) -> bool:
    """True when a run journal's last record is run.finished — the only
    moment its file may safely be rewritten out from under its owner. A
    parked, waiting or running run keeps every record it needs to resume
    in the live file, and a writer that holds the old inode open would go
    on appending to a file no longer at `path`."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return False
    lines = [line for line in raw.split(b"\n") if line.strip()]
    if not lines:
        return False
    try:
        last = json.loads(lines[-1])
    except (json.JSONDecodeError, ValueError):
        return False  # torn or corrupt: leave it to an operator
    return isinstance(last, dict) and last.get("type") == RUN_FINISHED


def compact_journal(path: str, keep_tail: int = 1) -> dict:
    """M8-0: manage journal growth. Verify, archive records 0..N-keep_tail-1
    verbatim (a self-verifying chain segment), then rewrite the live file as
    a `journal.snapshot` record plus the re-chained tail. Nothing is lost:
    the archive digest is bound into the snapshot record, and the snapshot
    also carries each run's resume state for the archived records (started /
    finished, turn, token and effect totals, work left dangling) — so a
    mid-flight journal that is compacted still replays like the full one,
    a durable fence commit included. Offline operation — run while no
    Ledger instance holds the file open (an open writer keeps appending to
    the replaced inode)."""
    with open(path, "rb") as f:
        raw = f.read()
    lines = [l for l in raw.split(b"\n") if l.strip()]
    records = [json.loads(l) for l in lines]
    verify_chain(records)
    if len(records) <= keep_tail:
        return {"compacted": False, "records": len(records),
                "archived": 0, "archive": None}
    cut = len(records) - keep_tail
    archived_lines = lines[:cut]
    tail = records[cut:]
    n = 1
    archive_path = f"{path}.archive-{n}.jsonl"
    while os.path.exists(archive_path):
        n += 1
        archive_path = f"{path}.archive-{n}.jsonl"
    archive_bytes = b"\n".join(archived_lines) + b"\n"
    with open(archive_path, "wb") as f:
        f.write(archive_bytes)
        f.flush()
        # the live file is about to drop these records: the archive must
        # be durable before it does, or a power cut loses them for good
        os.fsync(f.fileno())
    directory = os.path.dirname(os.path.abspath(path))
    _fsync_dir(directory)
    archive_digest = "sha256:" + hashlib.sha256(archive_bytes).hexdigest()
    last_archived = json.loads(archived_lines[-1])
    snapshot = {
        "v": PROTOCOL_VERSION, "seq": 0,
        "ts": wall_clock(), "type": JOURNAL_SNAPSHOT,
        "payload": {"covers_seq": last_archived["seq"],
                    "records": cut,
                    "archived_path": os.path.basename(archive_path),
                    "digest": archive_digest,
                    "archived": replay.summaries(records[:cut])},
        "prev": GENESIS_PREV,
    }
    snapshot["hash"] = record_hash(snapshot)
    new_records = [snapshot]
    prev_hash = snapshot["hash"]
    for i, rec in enumerate(tail):
        new_rec = dict(rec)
        new_rec["seq"] = i + 1
        new_rec["prev"] = prev_hash
        new_rec["hash"] = record_hash(new_rec)
        prev_hash = new_rec["hash"]
        new_records.append(new_rec)
    tmp = path + ".new"
    with open(tmp, "wb") as f:
        for rec in new_records:
            f.write(json.dumps(rec, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=False).encode("utf-8") + b"\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(directory)  # the rename itself must survive a power cut
    return {"compacted": True, "records": len(new_records),
            "archived": cut, "archive": archive_path,
            "digest": archive_digest}


def _fsync_dir(path: str) -> None:
    """Make a directory's entries durable (a created archive, a renamed
    journal). Best effort where directories cannot be opened (win32)."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _read_live(path: str) -> list:
    with open(path, "rb") as f:
        raw = f.read()
    return [json.loads(line) for line in raw.split(b"\n") if line.strip()]


def _expand_snapshots(records: list, directory: str, journal: str) -> list:
    out = []
    for rec in records:
        if rec.get("type") != JOURNAL_SNAPSHOT:
            out.append(rec)
            continue
        payload = rec["payload"]
        name = payload.get("archived_path", "")
        # the snapshot names one of the journal's own archives — a plain
        # sibling file, never a path somewhere else
        if not name.startswith(journal + ".archive-") or \
                os.path.basename(name) != name:
            raise ChainError(f"snapshot names a foreign archive: {name!r}")
        archive_path = os.path.join(directory, name)
        try:
            with open(archive_path, "rb") as f:
                raw = f.read()
        except OSError as e:
            raise ChainError(f"archive missing: {name} ({e})") from e
        if "sha256:" + hashlib.sha256(raw).hexdigest() != \
                payload.get("digest"):
            raise ChainError(f"archive altered: {name}")
        segment = [json.loads(line) for line in raw.split(b"\n")
                   if line.strip()]
        verify_chain(segment)
        out.extend(_expand_snapshots(segment, directory, journal))
    return out


def read_history(path: str) -> list:
    """Every record ever appended to `path`, oldest first: the live records
    with each `journal.snapshot` expanded into the records it archived
    (archives of archives included — every compaction archives the previous
    snapshot). Each archive is verified against the digest bound into its
    snapshot record; a missing or altered one raises ChainError.

    Seq numbers are original before each snapshot and re-chained after it:
    the result is history, not one verifiable chain."""
    directory = os.path.dirname(os.path.abspath(path))
    return _expand_snapshots(_read_live(path), directory,
                             os.path.basename(path))
