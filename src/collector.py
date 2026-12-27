"""M42: the garbage collector — nothing is deleted until the graph says
so.

Roots are the artifacts an operator explicitly pins plus every budget,
policy, agent, attestation, and workflow artifact (governance and
deployment surfaces are always live). Everything the lineage DAG
reaches from a root is kept. The rest is collectable — and even then,
sweeping only MOVES it: the artifact's stored content leaves the
artifact store for runs/trash/, and a `artifact.trashed` record in the
append-only trash ledger says what went. Nothing is deleted by this
module; forgetting aged trash is retention.py's call, and it is a
record too (`trash.purged`).

Review fixes: a committed sweep used to move nothing at all — it
appended the names to the trash ledger and left every artifact in the
registry — and wrote a record type the journal validator did not know,
so the trash journal never verified. Content is addressing, so an
artifact another surviving name aliases is never moved.
"""

import os
import time

from ledger import Ledger, read_history
from protocol import (ARTIFACT_RESTORED, ARTIFACT_TRASHED, TRASH_PURGED)

ROOT_KINDS = {"budget", "policy", "agent", "attestation", "workflow"}


def gc_plan(registry, pins=None) -> dict:
    """Partition all artifacts into keep and collect sets by lineage
    reachability from the roots."""
    from deps import build_graph, detect_cycles
    all_artifacts = registry.all_artifacts()
    names = {a["name"] for a in all_artifacts}
    graph = build_graph(registry)
    if detect_cycles(graph):
        # a cyclic graph is un-collectable — keep everything, say why
        return {"keep": sorted(names), "collect": [],
                "pinned": sorted(set(pins or []) & names),
                "reason": "graph has cycles — refusing to collect"}
    roots = {n for n in names
             if any(a["name"] == n and a["kind"] in ROOT_KINDS
                    for a in all_artifacts)}
    # M42: verified models and adapters are live — unverified ones are
    # collectable (the gate, as everywhere, decides what is trusted)
    for a in all_artifacts:
        if a["kind"] in ("model", "adapter") and \
                registry.gate_status(a["name"]) == "verified":
            roots.add(a["name"])
    roots |= set(pins or [])
    # a root anchors its whole connected component: everything it was
    # built from AND everything built on it, transitively — the audit
    # trail above a kept model must survive with it. BFS on the
    # undirected lineage graph.
    undirected = {}
    for node, parents in graph.items():
        undirected.setdefault(node, []).extend(parents)
        for parent in parents:
            undirected.setdefault(parent, []).append(node)
    keep = set(roots)
    stack = list(roots)
    while stack:
        node = stack.pop()
        for neighbor in undirected.get(node, []):
            if neighbor not in keep:
                keep.add(neighbor)
                stack.append(neighbor)
    collect = [a for a in all_artifacts
               if a["name"] not in keep
               and a["name"] not in roots]
    # dedupe by name (aliases share ids)
    collect_names = sorted({a["name"] for a in collect})
    return {"keep": sorted(keep), "collect": collect_names,
            "pinned": sorted(set(pins or []) & names)}


def _trash_journal(runs_dir: str) -> str:
    return os.path.join(runs_dir, "trash", "trash.journal.jsonl")


def trash_entries(runs_dir: str) -> dict:
    """{name: entry} for everything currently IN the trash — the latest
    `artifact.trashed` for a name, unless a later `artifact.restored` or
    `trash.purged` closed it. Read through compaction."""
    path = _trash_journal(runs_dir)
    if not os.path.isfile(path):
        return {}
    entries = {}
    for rec in read_history(path):
        payload = rec["payload"]
        name = payload.get("name")
        if name is None:
            continue
        if rec["type"] == ARTIFACT_TRASHED:
            entries[name] = dict(payload, ts=rec["ts"])
        elif rec["type"] in (ARTIFACT_RESTORED, TRASH_PURGED):
            entries.pop(name, None)
    return entries


def sweep(registry, plan, runs_dir, commit=False, now=None) -> dict:
    """Dry-run by default. With commit=True, each collected artifact's
    stored content moves to runs/trash/<artifact id>.json (recoverable —
    see restore) and the append-only trash ledger records it."""
    if not commit:
        return {"moved": [], "would_move": plan["collect"],
                "commit": False, "skipped": []}
    now = time.time() if now is None else now
    trash = os.path.join(runs_dir, "trash")
    os.makedirs(trash, exist_ok=True)
    collect = set(plan["collect"])
    # content addressing: two names may alias one stored artifact —
    # one that a surviving name still uses must stay in the store
    live_ids = {a["artifact_id"] for a in registry.all_artifacts()
                if a["name"] not in collect}
    moved, skipped = [], []
    ledger = Ledger(_trash_journal(runs_dir))
    ledger.open()
    try:
        for name in plan["collect"]:
            art = registry.by_name(name)
            if art is None:
                continue
            artifact_id = art["artifact_id"]
            if artifact_id in live_ids:
                skipped.append(name)
                continue
            try:
                path = registry.trash_content(artifact_id, trash)
            except OSError:
                # nothing stored to move (already pruned or trashed)
                skipped.append(name)
                continue
            ledger.append(ARTIFACT_TRASHED, {
                "name": name, "kind": art["kind"],
                "artifact_id": artifact_id, "trashed_at": now,
                "file": os.path.basename(path)})
            moved.append(name)
    finally:
        ledger.close()
    return {"moved": moved, "would_move": [], "commit": True,
            "skipped": skipped,
            "trash": trash if moved else None}


def restore(registry, runs_dir, name, now=None) -> dict:
    """Move a trashed artifact's content back into the store. The trash
    ledger says what is in the trash; this appends `artifact.restored`.
    Raises ValueError when the name is not in the trash or its content
    is gone."""
    now = time.time() if now is None else now
    entry = trash_entries(runs_dir).get(name)
    if entry is None:
        raise ValueError(f"{name!r} is not in the trash")
    trash = os.path.join(runs_dir, "trash")
    stored = entry.get("file")
    if stored:
        path = os.path.join(trash, stored)
        if not os.path.isfile(path):
            raise ValueError(f"the trashed content of {name!r} is gone")
        registry.restore_content(entry["artifact_id"], path)
    # an entry written before content was moved has nothing to bring
    # back: its artifact never left the store
    ledger = Ledger(_trash_journal(runs_dir))
    ledger.open()
    try:
        ledger.append(ARTIFACT_RESTORED, {
            "name": name, "artifact_id": entry.get("artifact_id"),
            "restored_at": now})
    finally:
        ledger.close()
    return entry
