"""Backup and restore (M8-1): a namespace survives the machine.

A backup is a directory containing the copied namespace tree plus a
MANIFEST.json listing every file with its sha256 and size. Derived caches
(memory index) are excluded — they rebuild on demand. Restore is
all-or-nothing twice over: every file is hash-verified before anything
is copied, the copy lands in a STAGING sibling of the destination and is
re-verified there, and only then is it swapped into place — the previous
namespace stays whole until the new one is complete, and any failure
cleans up leaving the destination exactly as it was (review fix: a
crash mid-restore used to leave a half-restored namespace).
"""

import hashlib
import json
import os
import shutil

EXCLUDED = {"memory-index.json"}


def _hash_file(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _inside(root: str, rel) -> str:
    """The on-disk path of a manifest entry. A manifest is a document a
    restore takes on faith, so every entry it names must be a relative
    path that stays inside the tree — an entry like `../x` (or an
    absolute one) would read, and write, outside the backup and the
    staging copy."""
    root = os.path.abspath(root)
    if not isinstance(rel, str) or not rel or os.path.isabs(rel) or \
            (os.name == "nt" and ":" in rel):
        raise ValueError(f"backup manifest path is not relative: {rel!r}")
    path = os.path.abspath(os.path.join(root, rel))
    if path != root and not path.startswith(root + os.sep):
        raise ValueError(f"backup manifest path escapes the backup: "
                         f"{rel!r}")
    return path


def backup_namespace(src: str, dest_parent: str) -> dict:
    ts = "latest"
    bdir = os.path.join(dest_parent, f"harnessos-backup-{ts}")
    if os.path.exists(bdir):
        n = 2
        while os.path.exists(f"{bdir}-{n}"):
            n += 1
        bdir = f"{bdir}-{n}"
    entries = []
    for root, dirs, files in os.walk(src):
        # never back up the backups directory into itself
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "backups")]
        for name in files:
            if name in EXCLUDED:
                continue
            src_path = os.path.join(root, name)
            rel = os.path.relpath(src_path, src)
            digest = _hash_file(src_path)
            entries.append({"path": rel, "sha256": digest,
                            "size": os.path.getsize(src_path)})
            dst_path = os.path.join(bdir, rel)
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)
            shutil.copy2(src_path, dst_path)
    manifest = {"files": entries, "source": os.path.abspath(src)}
    with open(os.path.join(bdir, "MANIFEST.json"), "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    return {"backup_dir": bdir, "files": len(entries)}


def restore_namespace(backup_dir: str, dest: str) -> dict:
    manifest_path = os.path.join(backup_dir, "MANIFEST.json")
    with open(manifest_path) as f:
        manifest = json.load(f)
    # verify everything in the backup before touching anything else
    for entry in manifest["files"]:
        path = _inside(backup_dir, entry["path"])
        if _hash_file(path) != entry["sha256"]:
            raise ValueError(f"backup corrupt: {entry['path']}")
    dest = os.path.abspath(dest)
    parent = os.path.dirname(dest)
    os.makedirs(parent, exist_ok=True)
    stage = f"{dest}.restore-staging-{os.getpid()}"
    previous = f"{dest}.previous-{os.getpid()}"
    for leftover in (stage, previous):
        if os.path.exists(leftover):
            shutil.rmtree(leftover, ignore_errors=True)
    swapped = False
    try:
        restored = []
        for entry in manifest["files"]:
            dst_path = _inside(stage, entry["path"])
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)
            shutil.copy2(_inside(backup_dir, entry["path"]), dst_path)
            restored.append(entry["path"])
        # the swap happens only when the staged namespace is complete
        # and byte-identical to the manifest
        for entry in manifest["files"]:
            staged = _inside(stage, entry["path"])
            if _hash_file(staged) != entry["sha256"]:
                raise ValueError(f"staged copy differs: {entry['path']}")
        if os.path.exists(dest):
            os.rename(dest, previous)
        os.rename(stage, dest)
        swapped = True
        return {"restored": len(restored), "dest": dest,
                "note": "derived caches rebuild on demand"}
    finally:
        if os.path.exists(stage):
            shutil.rmtree(stage, ignore_errors=True)
        if os.path.exists(previous):
            if swapped:
                # the new namespace is complete in place: release the old
                shutil.rmtree(previous, ignore_errors=True)
            else:
                # the restore failed after the swap began: put the old
                # namespace back — a failed restore changes nothing
                os.rename(previous, dest)
