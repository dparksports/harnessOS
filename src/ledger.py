"""Append-only hash-chained journal. Frozen contract: SPEC.md.

An append that returns is durable (fsync before return). open() tolerates a torn
trailing line (crash mid-write) by truncating to the last good offset, then
verifies the chain — an invalid journal is never appended to.
"""

import json
import os
from datetime import datetime, timezone

from protocol import GENESIS_PREV, PROTOCOL_VERSION, record_hash, validate_record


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
    def __init__(self, path: str, clock=None):
        self.path = path
        self.clock = clock or wall_clock
        self.fd = None
        self.records = []

    def open(self) -> "Ledger":
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        # O_APPEND is load-bearing: multiple Ledger instances (and processes)
        # share one journal file — every write must atomically land at EOF,
        # never at a stale fd offset (which would overwrite sibling records).
        self.fd = os.open(self.path,
                          os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o644)
        self._load()
        return self

    def reload(self) -> "Ledger":
        """Re-read records from disk. Required before appending when other
        Ledger instances (or processes) may have appended — seq/prev must be
        derived from the file, never from a stale in-memory view."""
        self.records = []
        self._load()
        return self

    def close(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    @property
    def cursor(self) -> int:
        """Resume cursor: number of durable records."""
        return len(self.records)

    def append(self, type: str, payload: dict) -> dict:
        record = {
            "v": PROTOCOL_VERSION,
            "seq": len(self.records),
            "ts": self.clock(),
            "type": type,
            "payload": payload,
            "prev": self.records[-1]["hash"] if self.records else GENESIS_PREV,
        }
        record["hash"] = record_hash(record)
        line = json.dumps(record, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False) + "\n"
        os.write(self.fd, line.encode("utf-8"))
        os.fsync(self.fd)
        self.records.append(record)
        return record

    def _load(self) -> None:
        size = os.fstat(self.fd).st_size
        if size == 0:
            return
        os.lseek(self.fd, 0, os.SEEK_SET)  # reads always start at byte 0
        data = os.read(self.fd, size)
        text = data.decode("utf-8")
        offset = 0
        for line in text.split("\n"):
            if line == "":
                break
            try:
                self.records.append(json.loads(line))
            except json.JSONDecodeError:
                if offset + len(line.encode("utf-8")) >= size:
                    # torn tail: crash mid-write; truncate to last good record
                    os.ftruncate(self.fd, offset)
                    os.fsync(self.fd)
                    print(f"[ledger] warning: truncated torn tail at offset {offset}",
                          file=os.sys.stderr)
                    break
                raise ChainError(f"corrupt journal line at offset {offset}")
            offset += len(line.encode("utf-8")) + 1
        verify_chain(self.records)

    @staticmethod
    def verify_file(path: str) -> None:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8")
        records = [json.loads(line) for line in text.split("\n") if line]
        verify_chain(records)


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
