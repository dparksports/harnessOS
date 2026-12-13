"""M23-1: event triggers — journal records, files, and webhook deliveries
wake governed runs or fire named events.

A trigger is journaled (`trigger.created`) and every firing is journaled
(`trigger.fired`) — including repeats being skipped, so the audit trail
shows quiet evidence. Firing is idempotent per (trigger, ref): a ref
already fired never fires again, across restarts. Actions either start a
run (goal + capabilities recorded at creation) or fire a named event that
resumes parked runs (M23-2).

Review fixes (M26-0): a trigger records where the system journal stood
at its creation — the head record's hash (`created_after_hash`; its seq
is kept as `created_at_seq` for display) — and fires only on records
appended AFTER that: a new trigger can no longer fire on records that
predate it. The anchor is a hash, not a seq: a compacted system journal
restarts its seq numbering, and a trigger anchored by seq alone would
stay silent until the new numbering passed its old watermark. The
durable cursor moves only when the scan actually consumed new records,
so a quiet tick no longer appends a cursor record (the trigger journal
no longer grows on every watch tick). The registry's own journal is
read through ledger.read_history, so compaction cannot make it forget
its triggers. A journal firing is keyed by the record's content identity
(`key`: type + ts + payload) as well as its seq-hash ref — compaction
rewrites the seq, prev and hash of every record it keeps, so a ref alone
fired the same record twice after a compaction.
"""

import hashlib
import os

from ledger import Ledger, read_history
from protocol import (JOURNAL_SNAPSHOT, TRIGGER_CREATED, TRIGGER_CURSOR,
                      TRIGGER_FIRED, canonicalize)

KINDS = ("journal", "file", "webhook")


def _record_key(rec) -> str:
    """A record's identity across a re-chain. Compaction keeps a record's
    type, ts and payload and rewrites its seq, prev and hash — so this,
    not `seq-hash`, is what says "the same record"."""
    body = canonicalize({"type": rec.get("type"), "ts": rec.get("ts"),
                         "payload": rec.get("payload")})
    return "rec-" + hashlib.sha256(body).hexdigest()[:16]


class TriggerRegistry:
    def __init__(self, runs_dir, manager=None):
        self.runs_dir = runs_dir
        self.path = os.path.join(runs_dir, "triggers.journal.jsonl")
        os.makedirs(runs_dir, exist_ok=True)
        self.journal = Ledger(self.path)
        self.manager = manager
        # M26-0: the scan position is durable — records that arrive
        # while the process is down are NEW relative to the persisted
        # cursor and fire on the next start. Whether a trigger matches a
        # record is decided per trigger by its created_at_seq, so the
        # boot anchor never depends on whatever happens to sit in the
        # manager's memory (an unopened manager used to anchor the
        # cursor at -1 and fire new triggers on old records).
        self._cursor = -1
        self._cursor_ts = None
        self.journal.open()  # idempotent; appends below need the fd
        for rec in self._records():
            payload = rec.get("payload", {})
            if rec["type"] == "trigger.cursor" and \
                    payload.get("cursor") is not None:
                self._cursor = payload["cursor"]
                self._cursor_ts = payload.get("cursor_ts")

    @property
    def _last_journal_seq(self) -> int:
        """The scan position (kept under its historical name — operators
        and tests read it; the persisted cursor record drives it)."""
        return self._cursor

    def _records(self):
        """Every record the trigger journal ever had, compaction
        archives expanded — a compacted trigger journal still lists its
        triggers and remembers its firings."""
        return read_history(self.journal.path)

    def _sysj_head(self):
        """The system journal's last (seq, hash), read from DISK (the
        manager's in-memory view may be empty or stale). (-1, None) when
        there is no journal."""
        path = os.path.join(self.runs_dir, "system.journal.jsonl")
        try:
            with open(path, "rb") as f:
                lines = [line for line in f.read().split(b"\n")
                         if line.strip()]
            if not lines:
                return -1, None
            import json
            last = json.loads(lines[-1])
            return int(last["seq"]), last.get("hash")
        except (OSError, ValueError, KeyError, TypeError):
            return -1, None

    def _sysj_head_seq(self) -> int:
        return self._sysj_head()[0]

    def create(self, kind, match, action, trigger_id=None) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown trigger kind: {kind!r}")
        if not isinstance(match, dict):
            raise ValueError("trigger match must be an object")
        if not isinstance(action, dict) or \
                not ("event" in action or "goal" in action):
            raise ValueError("trigger action needs 'event' or 'goal'")
        count = sum(1 for r in self._records()
                    if r["type"] == TRIGGER_CREATED)
        tid = trigger_id or f"trigger-{count + 1}"
        head_seq, head_hash = self._sysj_head()
        self.journal.append(TRIGGER_CREATED, {
            "trigger_id": tid, "kind": kind, "match": match,
            "action": action,
            # born with the journal standing at seq N: fires only on
            # records appended after it. The hash — not the seq — is the
            # anchor: it survives the seq numbering restarting at a
            # compaction (None = born before any record existed).
            "created_at_seq": head_seq,
            "created_after_hash": head_hash})
        return {"trigger_id": tid}

    def delete(self, trigger_id) -> None:
        self.journal.append(TRIGGER_CREATED, {"trigger_id": trigger_id,
                                              "deleted": True})

    def list(self):
        active = {}
        for rec in self._records():
            p = rec["payload"]
            if rec["type"] == TRIGGER_CREATED:
                if p.get("deleted"):
                    active.pop(p["trigger_id"], None)
                else:
                    active[p["trigger_id"]] = p
        return active

    def _already_fired(self, trigger_id, ref, key=None):
        for r in self._records():
            if r["type"] != TRIGGER_FIRED:
                continue
            payload = r["payload"]
            if payload["trigger_id"] != trigger_id:
                continue
            if payload["ref"] == ref or \
                    (key is not None and payload.get("key") == key):
                return True
        return False

    def fire(self, trigger_id, ref, params=None, key=None):
        """Fire a trigger for an external ref. Idempotent per ref — and,
        for a journal record, per `key` (the record's identity across a
        re-chain)."""
        trigger = self.list().get(trigger_id)
        if trigger is None:
            return None
        if self._already_fired(trigger_id, ref, key):
            return None
        action = trigger["action"]
        run_id = None
        event = None
        if "event" in action:
            event = action["event"]
        else:
            run_id = f"{trigger_id}.ref-{self._ref_slug(ref)}"
        record = self.journal.append(TRIGGER_FIRED, {
            "trigger_id": trigger_id, "ref": ref, "event": event,
            "run_id": run_id, "params": params or {}, "key": key})
        if self.manager is not None:
            if event:
                self.manager.resume_event(event)
            elif run_id:
                from scheduler import RunSpec
                capabilities = dict(trigger["action"].get("capabilities")
                                    or {})
                capabilities["unattended"] = True  # M23-3 guard applies
                self.manager.submit(RunSpec(
                    goal=action["goal"], run_id=run_id,
                    capabilities=capabilities,
                    steps=action.get("steps") or None,
                    max_total_tokens=action.get("max_total_tokens")))
        return record["payload"]

    @staticmethod
    def _ref_slug(ref):
        import re
        return re.sub(r"[^A-Za-z0-9_.-]", "_", str(ref))[:40]

    # -- source-specific checks -----------------------------------------

    def check_journal(self, records):
        """Feed new system-journal records; fire matching journal
        triggers. Returns fired payload dicts.

        A record is new when it is past the durable cursor. A trigger
        additionally only sees records past its own birth — a trigger
        born with the journal at record X never fires on X or anything
        before it. The cursor is persisted only when the scan consumed
        new records (no churn on quiet ticks)."""
        fired = []
        advanced = False
        seen_before = None
        if records and self._cursor is not None and \
                max(r["seq"] for r in records) < self._cursor:
            # the system journal was compacted and its seq numbering
            # restarted: the cursor's frame of reference is gone —
            # re-anchor it (firings stay idempotent per record key)
            # Firings recorded before keys existed name a record only by
            # its pre-compaction hash, which the re-chain destroyed: for
            # those, the last scan's timestamp is the witness — every
            # record at or before it was already seen.
            legacy = self._cursor_ts is not None and any(
                r["payload"].get("key") is None
                for r in self._records()
                if r["type"] == TRIGGER_FIRED)
            seen_before = self._cursor_ts if legacy else None
            self._cursor = -1
            self._cursor_ts = None
            advanced = True
        triggers = self.list()
        scans = bool(records) and any(
            t["kind"] == "journal" for t in triggers.values())
        if scans:
            # where each record sits in this scan, and whether the seq
            # numbering restarted (a compaction snapshot is in the chain)
            position = {rec.get("hash"): i for i, rec in enumerate(records)}
            restarted = any(rec["type"] == JOURNAL_SNAPSHOT
                            for rec in records)
        else:
            position, restarted = {}, False
        for i, rec in enumerate(records):
            seq = rec["seq"]
            if self._cursor is not None and seq <= self._cursor:
                continue
            advanced = True
            if seen_before is not None and rec.get("ts", "") <= seen_before:
                self._cursor = seq
                self._cursor_ts = rec["ts"]
                continue
            for tid, trigger in triggers.items():
                if trigger["kind"] != "journal":
                    continue
                if not self._born_before(trigger, rec, i, position,
                                         restarted):
                    continue  # the record predates the trigger
                match = trigger["match"]
                if match.get("record_type") and \
                        rec["type"] != match["record_type"]:
                    continue
                payload_sub = match.get("payload") or {}
                if payload_sub and not all(
                        rec["payload"].get(k) == v
                        for k, v in payload_sub.items()):
                    continue
                result = self.fire(tid, f"seq-{seq}-{rec['hash'][:12]}",
                                   params={"seq": seq},
                                   key=_record_key(rec))
                if result:
                    fired.append(result)
            self._cursor = seq
            self._cursor_ts = rec["ts"]
        if advanced and triggers:
            # persist the scan position only when it moved
            self.journal.append(TRIGGER_CURSOR,
                                {"cursor": self._cursor,
                                 "cursor_ts": self._cursor_ts})
        return fired

    @staticmethod
    def _born_before(trigger, rec, index, position, restarted) -> bool:
        """Was the trigger already born when this record was appended?

        The trigger's birth record (by hash) settles it whenever this
        scan contains it. When it does not, the record's seq is the only
        other witness — and a seq means nothing once the numbering
        restarted (a compacted journal's head record sits in an archive
        behind the whole live chain, so every live record is younger)."""
        birth = trigger.get("created_after_hash")
        if birth is None:
            # born before any record existed, or a trigger record from
            # before the hash anchor: the seq is all there is
            return bool(restarted) or \
                rec["seq"] > trigger.get("created_at_seq", -1)
        if birth in position:
            return index > position[birth]
        return bool(restarted) or \
            rec["seq"] > trigger.get("created_at_seq", -1)

    def check_files(self):
        """Fire file triggers for files present in their watched
        directory. Returns fired payload dicts."""
        fired = []
        for tid, trigger in self.list().items():
            if trigger["kind"] != "file":
                continue
            directory = trigger["match"].get("directory")
            if not directory or not os.path.isdir(directory):
                continue
            for name in sorted(os.listdir(directory)):
                ref = f"{directory}:{name}"
                result = self.fire(tid, ref,
                                   params={"path": os.path.join(directory,
                                                                name)})
                if result:
                    fired.append(result)
        return fired

    def webhook(self, trigger_id, params=None):
        """A webhook delivery for a webhook-kind trigger."""
        trigger = self.list().get(trigger_id)
        if trigger is None or trigger["kind"] != "webhook":
            return None
        ref = str((params or {}).get("delivery_id")
                  or f"delivery-{sum(1 for _ in self._records())}")
        return self.fire(trigger_id, ref, params=params)
