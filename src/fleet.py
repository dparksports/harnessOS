"""M28: the fleet OS — one machine keeps books; a fleet keeps the same
books everywhere.

Node identity: every runs directory names itself (`node.json`), and a
Fleet registry (`fleet.json`) lists known peers. Merge: per-node chains
are verified IN PLACE (never rewritten) and interleaved by timestamp
into one auditable timeline annotated with its node — a cross-node
story reads as one story while every chain stays independently
verifiable. Dispatch: a governed run lands on a peer over the M13 file
queue; the peer executes it under its OWN capabilities and monitor, and
the originating node journals the receipt when it comes home.
"""

import json
import os
import uuid
from datetime import datetime, timezone

from attenuate import narrow_capabilities
from dispatch import plain_job_id
from ledger import Ledger, read_history
from protocol import (DISPATCH_SENT, DISPATCH_RECEIVED,
                      valid_run_id)


def _now():
    return datetime.now(timezone.utc).isoformat()


def node_manifest(runs_dir, name=None) -> dict:
    """Read (or create) the node manifest for a runs directory and
    refresh its head pointer. Identity is durable, never hardcoded."""
    os.makedirs(runs_dir, exist_ok=True)
    path = os.path.join(runs_dir, "node.json")
    if os.path.exists(path):
        with open(path) as f:
            manifest = json.load(f)
    else:
        manifest = {"node_id": uuid.uuid4().hex[:12],
                    "name": name or os.path.basename(
                        os.path.abspath(runs_dir)),
                    "created_at": _now()}
    manifest["updated_at"] = _now()
    sysj = os.path.join(runs_dir, "system.journal.jsonl")
    manifest["head_seq"] = -1
    if os.path.exists(sysj):
        with open(sysj) as f:
            head = sum(1 for line in f if line.strip())
        manifest["head_seq"] = head - 1 if head else -1
    with open(path, "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    return manifest


class Fleet:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.path = os.path.join(self.root, "fleet.json")

    def _load(self) -> dict:
        if os.path.exists(self.path):
            with open(self.path) as f:
                return json.load(f)
        return {"nodes": []}

    def _save(self, data) -> None:
        os.makedirs(self.root, exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(data, f, indent=2, sort_keys=True)

    def register(self, runs_dir, name=None) -> dict:
        manifest = node_manifest(runs_dir, name=name)
        data = self._load()
        data["nodes"] = [n for n in data["nodes"]
                         if n["node_id"] != manifest["node_id"]]
        data["nodes"].append({"node_id": manifest["node_id"],
                              "name": manifest["name"],
                              "runs_dir": os.path.abspath(runs_dir)})
        self._save(data)
        return manifest

    def nodes(self) -> list:
        return self._load()["nodes"]

    # -- the fleet timeline (M28-1) ----------------------------------

    def merge(self) -> dict:
        """One auditable timeline over every node. Per-node chains are
        verified in place; a broken node poisons the merge loudly.
        Journals are read through ledger.read_history, so a compacted
        journal still contributes its ARCHIVED records to the timeline
        (an altered or missing archive breaks the node, on the record).
        Verification follows ledger.Ledger.verify_file: the LIVE chain
        must verify as a chain, and every archive behind the snapshot
        must be present and digest-intact."""
        events = []
        verified_nodes = []
        broken = []
        for node in self.nodes():
            sysj = os.path.join(node["runs_dir"], "system.journal.jsonl")
            if not os.path.exists(sysj):
                continue
            try:
                Ledger.verify_file(sysj)
                records = read_history(sysj)
            except Exception as e:  # noqa: BLE001 — merge reports, loudly
                broken.append({"node": node["node_id"], "error": str(e)})
                continue
            verified_nodes.append(node["node_id"])
            for rec in records:
                events.append({"node": node["node_id"],
                               "seq": rec["seq"], "ts": rec["ts"],
                               "type": rec["type"],
                               "payload": rec["payload"]})
            # the operational story includes each run's own journal —
            # run.finished lives there, not in the system journal
            for name in sorted(os.listdir(node["runs_dir"])):
                jp = os.path.join(node["runs_dir"], name, "journal.jsonl")
                if not os.path.isfile(jp):
                    continue
                try:
                    Ledger.verify_file(jp)
                    run_recs = read_history(jp)
                except Exception as e:  # noqa: BLE001 — merge reports
                    broken.append({"node": node["node_id"],
                                   "error": f"{name}: {e}"})
                    continue
                for rec in run_recs:
                    events.append({"node": node["node_id"],
                                   "run": name, "seq": rec["seq"],
                                   "ts": rec["ts"], "type": rec["type"],
                                   "payload": rec["payload"]})
        events.sort(key=lambda e: (e["ts"], e["node"], e["seq"]))
        return {"nodes": verified_nodes, "broken": broken,
                "events": events}

    # -- cross-node dispatch (M28-2) ---------------------------------

    def dispatch(self, runs_dir, peer_node_id, goal, steps,
                 capability_ceiling=None, job_id=None,
                 min_reputation=None, trace_id=None) -> str:
        """Send a governed run to a peer. Only the goal, steps, and a
        capability CEILING travel — the peer executes under its own
        monitor with its own grants, capped by what was sent.
        M31-2: with min_reputation set, an unproven or failing peer is
        refused — trust is earned from dispatch receipts, ledger-only."""
        peer = next((n for n in self.nodes()
                     if n["node_id"] == peer_node_id), None)
        if peer is None:
            raise ValueError(f"unknown peer {peer_node_id!r}")
        if min_reputation is not None:
            mgr = self._manager(runs_dir)
            mgr.sysj.open()
            mgr.sysj.reload()
            # reputation reads history, not the live file: compaction may
            # have archived the receipts that earned a peer its trust
            rep = peer_reputation(read_history(mgr.sysj.path)) \
                .get(peer_node_id)
            if rep is None:
                raise ValueError(
                    f"peer {peer_node_id!r} has no dispatch history — "
                    f"unproven, and min_reputation is {min_reputation}")
            if rep["ratio"] < min_reputation:
                raise ValueError(
                    f"peer {peer_node_id!r} reputation {rep['ratio']} "
                    f"below minimum {min_reputation}")
        queue_dir = os.path.join(self.root, "dispatch")
        from dispatch import Dispatcher
        job_id = job_id or f"job-{uuid.uuid4().hex[:8]}"
        Dispatcher(queue_dir).submit(job_id, {
            "goal": goal, "steps": steps,
            "capability_ceiling": capability_ceiling or {},
            "from_node": node_manifest(runs_dir)["node_id"],
            "peer": peer_node_id})
        mgr = self._manager(runs_dir)
        mgr.sysj.open()
        mgr.sysj.append(DISPATCH_SENT, {
            "job_id": job_id, "peer": peer_node_id, "goal": goal,
            "trace_id": trace_id or job_id, "cause_run_id": "operator"})
        return job_id

    def _manager(self, runs_dir):
        from scheduler import RunManager
        return RunManager(runs_dir, max_workers=2)

    def poll(self, runs_dir, job_id):
        """Fetch a dispatched job's result; on first sight, journal the
        receipt at home. Returns None until the peer completes. The
        dedup/history read goes through ledger.read_history so a
        compacted system journal still shows the earlier dispatch.sent /
        dispatch.received records."""
        queue_dir = os.path.join(self.root, "dispatch")
        from dispatch import Dispatcher
        result = Dispatcher(queue_dir).poll_result(job_id)
        if result is None:
            return None
        mgr = self._manager(runs_dir)
        mgr.sysj.open()
        mgr.sysj.reload()
        history = read_history(mgr.sysj.path)
        sent = next((r for r in history
                     if r["type"] == DISPATCH_SENT and
                     r["payload"].get("job_id") == job_id), None)
        trace_id = sent["payload"].get("trace_id") if sent else job_id
        already = any(r["type"] == DISPATCH_RECEIVED and
                      r["payload"].get("job_id") == job_id
                      for r in history)
        if not already:
            mgr.sysj.append(DISPATCH_RECEIVED, {
                "job_id": job_id,
                "outcome": result.get("outcome"),
                "remote_run_id": result.get("remote_run_id"),
                "node": result.get("node"),
                "trace_id": trace_id})
        return result


class PeerWorker:
    """The peer side of dispatch: claim jobs, execute them as normal
    governed runs under this node's monitor, complete with a receipt.

    Review fix: the capabilities a dispatch carries are NEVER taken at
    face value — they are narrowed through attenuate.narrow_capabilities
    against this node's explicit `visitor_grants` (default: none, i.e. a
    visitor receives nothing that was not granted to visitors). A
    ceiling that asks for more than this node grants visitors is
    refused on the record (dispatch.refused in this node's journal, and
    a refused receipt home), not quietly trimmed.
    """

    def __init__(self, root, runs_dir, name=None, visitor_grants=None):
        self.root = os.path.abspath(root)
        self.runs_dir = os.path.abspath(runs_dir)
        self.manifest = node_manifest(self.runs_dir, name=name)
        self.queue_dir = os.path.join(self.root, "dispatch")
        self.visitor_grants = dict(visitor_grants) \
            if isinstance(visitor_grants, dict) else {}

    def _refuse(self, dispatcher, job_id, reason) -> dict:
        """Refuse a job on the record: journal it here, complete with a
        refused receipt so the queue does not loop on it."""
        from scheduler import RunManager
        mgr = RunManager(self.runs_dir, max_workers=2)
        mgr.sysj.open()
        mgr.sysj.append("dispatch.refused",
                        {"job_id": job_id, "reason": reason,
                         "node": self.manifest["node_id"]})
        mgr.sysj.close()
        result = {"job_id": job_id, "outcome": "refused", "reason": reason,
                  "remote_run_id": None, "node": self.manifest["node_id"]}
        dispatcher.complete(job_id, result)
        return result

    def work_one(self) -> dict:
        """Claim and execute one job, if any are pending. Returns the
        receipt (or None when the queue is empty)."""
        from dispatch import Dispatcher
        d = Dispatcher(self.queue_dir)
        job = d.claim()
        if job is None:
            return None
        # the payload is parsed and validated BEFORE anything can turn
        # an error into a receipt — a malformed dispatch is refused
        # loudly, never masked as finished work. The job id becomes a
        # run id here (and a file name in the queue): a plain one only.
        job_id = job.get("job_id")
        spec = job.get("spec")
        if not plain_job_id(job_id) or \
                not valid_run_id(f"dispatched-{job_id}") or \
                not isinstance(spec, dict) or \
                not isinstance(spec.get("goal"), str) or \
                not (spec.get("steps") is None or
                     isinstance(spec.get("steps"), list)):
            return self._refuse(d, job_id if isinstance(job_id, str)
                                else "?", "malformed dispatch payload")
        # THE one narrowing rule: the dispatch ceiling must fit inside
        # what this node grants to visiting peers
        caps, reason = narrow_capabilities(
            self.visitor_grants, spec.get("capability_ceiling") or {})
        if reason:
            return self._refuse(d, job_id, reason)
        caps["unattended"] = True  # M23-3: remote work fails closed
        from scheduler import RunManager, RunSpec
        mgr = RunManager(self.runs_dir, max_workers=2)
        run_id = f"dispatched-{job_id}"
        remote = RunSpec(goal=spec["goal"], run_id=run_id,
                         capabilities=caps, steps=spec.get("steps"),
                         clock=None)
        remote.trace_id = job_id  # M34-0: one trace, two nodes
        mgr.submit(remote)
        outcomes = mgr.run_all()
        result = {"job_id": job_id, "outcome":
                  outcomes.get(run_id, "unknown"),
                  "remote_run_id": run_id, "node": self.manifest["node_id"]}
        d.complete(job_id, result)
        return result


def peer_reputation(records) -> dict:
    """M31-2: per-node trust derived from the ledger only — dispatch
    receipts (dispatch.received) build each peer's finished/failed
    record. No history means no reputation ({}), which a min_reputation
    gate treats as unproven."""
    out = {}
    for rec in records:
        if rec["type"] != "dispatch.received":
            continue
        node = rec["payload"].get("node")
        if not node:
            continue
        stats = out.setdefault(node, {"finished": 0, "failed": 0,
                                      "total": 0})
        stats["total"] += 1
        if rec["payload"].get("outcome") == "finished":
            stats["finished"] += 1
        else:
            stats["failed"] += 1
    for stats in out.values():
        stats["ratio"] = (round(stats["finished"] / stats["total"], 4)
                          if stats["total"] else 0.0)
    return out


def _gossip_cycle(runs_dir, registry, gossip_dir, instance_name) -> dict:
    """M31-3: the learning loop — publish everything this node has
    verified (publication is idempotent per name), then import arrivals
    with local re-verification. Returns the cycle's counts."""
    from federation import Federation
    # a node holding the federation key must publish SIGNED artifacts:
    # unsigned ones are exactly what its peers (same key) refuse
    fed = Federation(runs_dir, gossip_dir, instance_name,
                     signing_key=getattr(registry, "signing_key", None))
    published_facts = published_skills = 0
    for art in registry.all("fact"):
        if art["name"].startswith("rejected-import:"):
            continue
        fed.publish_fact(art["content"])
        published_facts += 1
    for art in registry.all("skill"):
        fed.publish_skill(art["name"], art["content"])
        published_skills += 1
    imported_facts = fed.import_facts(registry)
    refusals = list(getattr(fed, "last_refusals", []))
    imported_skills = fed.import_skills(registry)
    refusals += getattr(fed, "last_refusals", [])
    return {"published_facts": published_facts,
            "published_skills": published_skills,
            "imported_facts": imported_facts,
            "imported_skills": imported_skills,
            "refusals": refusals}
