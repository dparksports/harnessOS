"""M46: the retention policy — the OS forgets on purpose.

A `retention` artifact declares trash_age_s and compact_threshold;
`apply_retention` forgets trash entries older than the window and
compacts journals past the threshold. The watch loop applies it every
maintenance pass. Everything it does is a record.

Review fixes: aging used to REWRITE the trash journal (records were
edited out of it), which left a journal of record that no longer
verified. Aging is now a `trash.purged` record in the same append-only
ledger, and only journals at rest are compacted (a parked or running
run keeps the journal it needs to resume).
"""

import os
import time
from datetime import datetime

from collector import trash_entries
from ledger import ChainError, Ledger, compact_journal, journal_at_rest


def _trashed_at(entry) -> float:
    """When an entry was trashed, as epoch seconds (None when the record
    cannot be dated — such an entry is never purged)."""
    stamp = entry.get("trashed_at")
    if isinstance(stamp, (int, float)) and not isinstance(stamp, bool):
        return float(stamp)
    try:
        return datetime.fromisoformat(str(entry.get("ts"))).timestamp()
    except (ValueError, TypeError, OSError):
        return None


def apply_retention(runs_dir, registry, now=None) -> dict:
    now = time.time() if now is None else now
    policy = _policy(registry)
    report = {"trash_purged": 0, "journals_compacted": 0}
    trash_dir = os.path.join(runs_dir, "trash")
    trash_journal = os.path.join(trash_dir, "trash.journal.jsonl")
    age_s = policy.get("trash_age_s")
    if age_s is not None and os.path.isfile(trash_journal):
        try:
            # opening verifies the chain: a trash ledger that does not
            # verify is never purged from
            ledger = Ledger(trash_journal)
            ledger.open()
        except ChainError as e:
            report["trash_error"] = f"trash journal does not verify: {e}"
        else:
            try:
                for name, entry in sorted(trash_entries(runs_dir).items()):
                    when = _trashed_at(entry)
                    if when is None or now - when <= age_s:
                        continue
                    stored = entry.get("file")
                    if stored:
                        os.path.basename(stored) == stored and \
                            os.path.isfile(os.path.join(trash_dir, stored)) \
                            and os.remove(os.path.join(trash_dir, stored))
                    ledger.append("trash.purged", {
                        "name": name,
                        "artifact_id": entry.get("artifact_id"),
                        "trashed_at": when, "purged_at": now})
                    report["trash_purged"] += 1
            finally:
                ledger.close()
    threshold = policy.get("compact_threshold")
    if threshold:
        for name in sorted(os.listdir(runs_dir)):
            jp = os.path.join(runs_dir, name, "journal.jsonl")
            # at rest only: a parked or running run keeps its journal
            if os.path.isfile(jp) and \
                    os.path.getsize(jp) > threshold and \
                    journal_at_rest(jp):
                compact_journal(jp, keep_tail=20)
                report["journals_compacted"] += 1
    return report


def _policy(registry) -> dict:
    arts = registry.all("retention")
    return arts[-1]["content"] if arts else {}
