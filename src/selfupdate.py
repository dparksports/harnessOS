"""Self-update as a governed effect (SPEC v3, M51).

The OS updating itself is the most dangerous effect a node can execute,
so it goes through the same door as everything else: an `update.apply`
intent, gated by `allow_update`, NON-idempotent (fenced — see fencing.py),
executed as an A/B slot flip with a journaled receipt and a rollback path.
The migration harness (M8) runs on boot inside the attestation framework;
this module is the effect side: which slot is active, what version it
holds, and how to flip back.

Slot state is one JSON file; flips are journaled by the caller (the agent
journals update.applied / update.rolled_back around the effect, exactly
like every other receipt).
"""

import json
import os
import re

_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._+-]*$")


def validate_manifest(manifest) -> str:
    """'' when the manifest is well-formed, else the reason. Pure."""
    if not isinstance(manifest, dict):
        return "manifest must be an object"
    version = manifest.get("version")
    if not isinstance(version, str) or not _VERSION_RE.match(version):
        return "manifest.version must be a sane version string"
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        return "manifest requires a non-empty artifacts list"
    for art in artifacts:
        if not isinstance(art, dict) or \
                not isinstance(art.get("name"), str) or not art.get("name"):
            return "each artifact requires a name"
        sha = art.get("sha256")
        if not isinstance(sha, str) or not re.fullmatch(
                r"[0-9a-f]{64}", sha):
            return f"artifact {art.get('name')!r} requires a hex sha256"
    return ""


def _load(state_path: str) -> dict:
    if not os.path.exists(state_path):
        return {"active": "A", "versions": {"A": None, "B": None}}
    try:
        with open(state_path) as f:
            state = json.load(f)
    except ValueError as e:
        # never fall back to defaults: that would silently report the
        # node as running slot A with no version after a torn write
        raise ValueError(f"slot state {state_path!r} is unreadable: {e}")
    if not isinstance(state, dict) or \
            state.get("active") not in ("A", "B") or \
            not isinstance(state.get("versions"), dict):
        raise ValueError(f"slot state {state_path!r} is malformed")
    return state


def _fsync_dir(path: str) -> None:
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


def _save(state_path: str, state: dict) -> None:
    """Atomic and durable: write beside, fsync, rename, fsync the
    directory. A torn slot-state file is a node that cannot say which
    slot it is running."""
    directory = os.path.dirname(os.path.abspath(state_path))
    os.makedirs(directory, exist_ok=True)
    tmp = state_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, state_path)
    _fsync_dir(directory)


def _sha256(path: str) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_staged(manifest: dict, staging_dir: str) -> str:
    """'' when every artifact the manifest names is staged and hashes to
    the declared sha256, else the reason. This is the only thing that
    makes the manifest's digests a gate rather than decoration."""
    if not isinstance(staging_dir, str) or not staging_dir:
        return "no staging directory: nothing to verify the digests against"
    for art in manifest.get("artifacts", []):
        path = os.path.join(staging_dir, art["name"])
        if os.path.basename(art["name"]) != art["name"] or \
                not os.path.isfile(path):
            return f"artifact {art['name']!r} is not staged"
        if _sha256(path) != art["sha256"]:
            return f"artifact {art['name']!r} does not match its sha256"
    return ""


def apply_update(state_path: str, manifest: dict, staging_dir=None) -> dict:
    """Flip to the inactive slot and stamp it with the manifest version.
    The previously active slot is kept verbatim — that IS the rollback.

    What this is: a durable, journaled slot flip whose manifest digests
    are VERIFIED against staged files when a staging directory is given
    (the intent's `staging_dir`, or the manifest's own). What it is not:
    an installer — copying staged bytes into a slot is the bootloader's
    job on real hardware and is not implemented here. Without a staging
    directory the flip still happens and the receipt says so
    (`verified: false`); it never claims a verification it did not make."""
    err = validate_manifest(manifest)
    if err:
        return {"kind": "update_apply", "error": err}
    staging = staging_dir or manifest.get("staging_dir")
    reason = verify_staged(manifest, staging) if staging else \
        "no staging directory given"
    if staging and reason:
        return {"kind": "update_apply", "error": reason, "verified": False}
    state = _load(state_path)
    target = "B" if state["active"] == "A" else "A"
    state["versions"][target] = manifest["version"]
    state["active"] = target
    _save(state_path, state)
    receipt = {"kind": "update_apply", "version": manifest["version"],
               "slot": target, "previous_slot": "A" if target == "B" else "B",
               "rollback": "A" if target == "B" else "B",
               "verified": not reason}
    if not reason:
        receipt["artifacts"] = {art["name"]: art["sha256"]
                                for art in manifest["artifacts"]}
    else:
        receipt["note"] = reason
    return receipt


def rollback(state_path: str) -> dict:
    """Flip back to the inactive slot. The old slot's version stays
    recorded — rolling back does not erase history."""
    state = _load(state_path)
    target = "B" if state["active"] == "A" else "A"
    state["active"] = target
    _save(state_path, state)
    return {"kind": "update_rollback", "slot": target,
            "version": state["versions"].get(target)}


def active_slot(state_path: str) -> dict:
    state = _load(state_path)
    return {"slot": state["active"],
            "version": state["versions"].get(state["active"])}
