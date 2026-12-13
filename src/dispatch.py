"""Remote compute dispatch (M13-1): a file-based job queue for training
and evaluation work. Workers poll the dispatch directory, claim jobs, and
write results back. The dispatching manager's run resumes when the result
appears.

Review fixes (M13/M37): a claim is now an exclusive file create in
claimed/ — exactly one worker ever wins a job, no matter how many
processes race; the losers move on to the next job instead of crashing
or double-claiming. The claim records who took the job and when, so
staleness is real: requeue_stale returns only claims older than the
stale horizon (never work a live worker may still be executing — that
is the fencing rule: already-committed work is superseded, not re-run).
"""

import hashlib
import json
import os
import time

DEFAULT_STALE_AFTER_S = 15 * 60.0


def plain_job_id(job_id) -> bool:
    """A job id is a file name here (pending/<id>.json, results/<id>…):
    it must be one plain component, never a path."""
    return isinstance(job_id, str) and bool(job_id) and \
        len(job_id) <= 128 and not job_id.startswith(".") and \
        all(c.isalnum() or c in "-_." for c in job_id)


def _result_name(job_id) -> str:
    """The result file's stem for a job id read back from the queue. A
    plain id names its file; anything else (a forged queue entry) is
    hashed, so it can never carry a path out of results/."""
    if plain_job_id(job_id):
        return job_id
    return "job-" + hashlib.sha256(
        str(job_id).encode("utf-8")).hexdigest()[:16]


def _atomic_write_json(path: str, payload: dict) -> None:
    """Write JSON so a reader never sees a torn file: temp file, fsync,
    atomic rename."""
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(payload, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class Dispatcher:
    def __init__(self, dispatch_dir: str,
                 stale_after_s: float = DEFAULT_STALE_AFTER_S):
        self.dispatch_dir = os.path.abspath(dispatch_dir)
        self.pending = os.path.join(self.dispatch_dir, "pending")
        self.claimed = os.path.join(self.dispatch_dir, "claimed")
        self.results = os.path.join(self.dispatch_dir, "results")
        for d in (self.pending, self.claimed, self.results):
            os.makedirs(d, exist_ok=True)
        # how long a claim may sit without a result before it counts as
        # abandoned (requeue_stale's default horizon)
        self.stale_after_s = float(stale_after_s)

    def submit(self, job_id: str, spec: dict) -> str:
        if not plain_job_id(job_id):
            raise ValueError(f"not a plain job id: {job_id!r}")
        path = os.path.join(self.pending, f"{job_id}.json")
        _atomic_write_json(path, {"job_id": job_id, "spec": spec})
        return path

    def claim(self, worker=None) -> dict:
        """Claim the oldest pending job (FIFO). Atomic across processes:
        the claim lands as an O_EXCL create in claimed/, so when two
        workers race, exactly one wins and the other goes on to the next
        job. Returns {job_id, spec, claimed_at, claimed_by} or None when
        the queue is empty."""
        for name in sorted(os.listdir(self.pending)):
            if not name.endswith(".json"):
                continue
            src = os.path.join(self.pending, name)
            dst = os.path.join(self.claimed, name)
            try:
                with open(src) as f:
                    job = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue  # torn or vanished: nothing claimable here
            stamp = {"job": {"job_id": job.get("job_id"),
                             "spec": job.get("spec")},
                     "claimed_at": time.time(),
                     "claimed_by": worker or f"pid-{os.getpid()}"}
            try:
                fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                             0o644)
            except FileExistsError:
                continue  # another worker just won this job; next one
            try:
                with os.fdopen(fd, "w") as f:
                    json.dump(stamp, f, sort_keys=True)
                    f.flush()
                    os.fsync(f.fileno())
                os.remove(src)
            except BaseException:
                # release the claim — the job stays in pending for a
                # worker that is actually alive
                try:
                    os.remove(dst)
                except OSError:
                    pass
                raise
            out = dict(job)
            out["claimed_at"] = stamp["claimed_at"]
            out["claimed_by"] = stamp["claimed_by"]
            return out
        return None

    def complete(self, job_id: str, result: dict) -> None:
        path = os.path.join(self.results,
                            f"{_result_name(job_id)}.result.json")
        _atomic_write_json(path, {"job_id": job_id, "result": result})

    @staticmethod
    def _claim_age(stamp: dict, claim_path: str):
        """Seconds since the claim was taken. The stamp's own timestamp
        is the witness; a claim with none worth reading (torn mid-write,
        or written by an older version) falls back to the file's age —
        never to "stale at once", because the worker that took it may
        still be alive."""
        claimed_at = stamp.get("claimed_at") if isinstance(stamp, dict) \
            else None
        try:
            return time.time() - float(claimed_at)
        except (TypeError, ValueError):
            pass
        try:
            return time.time() - os.stat(claim_path).st_mtime
        except OSError:
            return None

    def requeue_stale(self, max_age_s: float = None) -> int:
        """M37-3, review fix: a peer killed between claim and complete
        leaves its job in claimed/ with no result — return such a job to
        pending so a worker can finish it. A claim is stale only when it
        is older than `max_age_s` (default: the dispatcher's
        stale_after_s horizon): a FRESH claim is never requeued, because
        a live worker may still be executing it — re-running that work
        would break at-most-once for non-idempotent effects (the fencing
        rule in fencing.py). Returns the number requeued."""
        horizon = self.stale_after_s if max_age_s is None else max_age_s
        requeued = 0
        for name in sorted(os.listdir(self.claimed)):
            if not name.endswith(".json"):
                continue
            file_stem = name[:-len(".json")]
            job_path = os.path.join(self.claimed, name)
            pending_path = os.path.join(self.pending, name)
            try:
                with open(job_path) as f:
                    stamp = json.load(f)
            except json.JSONDecodeError:
                # torn: its worker died between the exclusive create and
                # the stamp. Only the pending copy can still say what the
                # job was; without one the spec is gone and an operator
                # has to look.
                if not os.path.exists(pending_path):
                    continue
                stamp = None
            except OSError:
                continue
            age = self._claim_age(stamp, job_path)
            if age is not None and age < horizon:
                continue  # claimed too recently — someone may be working
            stamp = stamp if isinstance(stamp, dict) else {}
            job = stamp.get("job")
            if not isinstance(job, dict):
                # a legacy claimed file: the job fields rode on top
                job = {k: stamp[k] for k in ("job_id", "spec")
                       if k in stamp}
            # the result is filed under the id the job itself carries
            # (which for an honest queue entry is the claim file's name)
            ids = {file_stem, stamp.get("job_id"),
                   job.get("job_id") if isinstance(job, dict) else None}
            if any(os.path.exists(os.path.join(
                    self.results, f"{_result_name(i)}.result.json"))
                   for i in ids):
                continue  # the work finished; nothing to redo
            try:
                os.remove(job_path)
            except OSError:
                continue
            if any(os.path.exists(os.path.join(
                    self.results, f"{_result_name(i)}.result.json"))
                   for i in ids):
                continue  # completed while we looked: nothing to redo
            if not os.path.exists(pending_path):
                # a crash between claim-create and pending-remove leaves
                # both copies; the pending one already holds the job
                _atomic_write_json(pending_path, job)
            requeued += 1
        return requeued

    def poll_result(self, job_id):
        path = os.path.join(self.results,
                            f"{_result_name(job_id)}.result.json")
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f).get("result")
        return None
