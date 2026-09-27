"""The effector: executes ADMITTED intents. Frozen contract: SPEC.md.

Admission is the caller's job — the agent loop journals the admission before
calling execute(). The effector never reads capabilities and never decides;
`read_roots` is configuration wired by the caller (which absolute paths it may
touch), not policy evaluation.
"""

import os
import subprocess
import urllib.request

from protocol import INLINE_LIMIT, PREVIEW_CHARS

MAX_FETCH_BODY = 1024 * 1024


class Effector:
    def __init__(self, workspace: str, read_roots=None, run_manager=None):
        self.workspace = os.path.abspath(workspace)
        self.read_roots = [os.path.abspath(r) for r in (read_roots or [])]
        self.run_manager = run_manager
        os.makedirs(self.workspace, exist_ok=True)
        os.makedirs(os.path.join(self.workspace, "artifacts"), exist_ok=True)

    def execute(self, intent: dict, intent_id: str, run_id=None) -> dict:
        kind = intent.get("kind")
        if kind == "write_file":
            return self._write_file(intent)
        if kind == "read_file":
            return self._read_file(intent, intent_id)
        if kind == "list_dir":
            return self._list_dir(intent)
        if kind == "run_command":
            return self._run_command(intent, intent_id)
        if kind == "fetch_url":
            return self._fetch_url(intent, intent_id)
        if kind == "spawn_run":
            return self._spawn_run(intent, intent_id, run_id)
        raise ValueError(f"effector cannot execute intent kind: {kind!r}")

    def _spawn_run(self, intent: dict, intent_id: str, run_id) -> dict:
        """Admitted fan-out: submit the child to the attached RunManager.
        Children never spawn (allow_spawn is stripped; depth level 1)."""
        if self.run_manager is None:
            return {"kind": "spawn_run", "error": "no run manager attached"}
        try:
            child_run_id = self.run_manager.submit_child(
                parent_run_id=run_id or "unknown",
                intent_id=intent_id,
                child_goal=intent["child_goal"],
                child_steps=intent.get("child_steps"),
                child_capabilities=intent.get("child_capabilities") or {},
                max_total_tokens=intent.get("child_max_total_tokens"))
        except Exception as e:  # noqa: BLE001 — errors become receipts
            return {"kind": "spawn_run", "error": str(e)}
        return {"kind": "spawn_run", "child_run_id": child_run_id}

    def _resolve_readable(self, path: str):
        """Absolute path inside the workspace, else under a configured read root."""
        if path.startswith("/"):
            full = os.path.abspath(path)
        else:
            full = os.path.abspath(os.path.join(self.workspace, path))
        if full.startswith(self.workspace + os.sep):
            return full
        for root in self.read_roots:
            if full == root or full.startswith(root + os.sep):
                return full
        return None

    def _write_file(self, intent: dict) -> dict:
        full = os.path.abspath(os.path.join(self.workspace, intent["path"]))
        if not full.startswith(self.workspace + os.sep):
            return {"kind": "write_file", "path": intent["path"],
                    "error": "path escapes workspace"}
        data = intent.get("content", "").encode("utf-8")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        return {"kind": "write_file", "path": intent["path"],
                "bytes_written": len(data)}

    def _read_file(self, intent: dict, intent_id: str) -> dict:
        path = intent["path"]
        full = self._resolve_readable(path)
        if full is None:
            return {"kind": "read_file", "path": path,
                    "error": "path outside workspace and read roots"}
        if not os.path.isfile(full):
            return {"kind": "read_file", "path": path, "error": "not a file"}
        offset = int(intent.get("offset") or 0)
        length = intent.get("length")
        with open(full, "rb") as f:
            f.seek(offset)
            data = f.read(int(length)) if length else f.read()
        receipt = {"kind": "read_file", "path": path, "offset": offset,
                   "bytes_read": len(data)}
        receipt.update(self._body_payload(intent_id, "content", data))
        return receipt

    def _list_dir(self, intent: dict) -> dict:
        rel = intent.get("path") or ""
        full = self._resolve_readable(rel) if rel else self.workspace
        if full is None:
            return {"kind": "list_dir", "path": rel,
                    "error": "path outside workspace and read roots"}
        if not os.path.isdir(full):
            return {"kind": "list_dir", "path": rel, "error": "not a directory"}
        entries = []
        for name in sorted(os.listdir(full)):
            p = os.path.join(full, name)
            entries.append({
                "name": name,
                "type": "dir" if os.path.isdir(p) else "file",
                "size": os.path.getsize(p) if os.path.isfile(p) else None,
            })
        return {"kind": "list_dir", "path": rel, "count": len(entries),
                "entries": entries}

    def _run_command(self, intent: dict, intent_id: str) -> dict:
        try:
            proc = subprocess.run(
                intent["argv"], cwd=self.workspace, timeout=10,
                capture_output=True, text=True,
            )
            exit_or_error = {"exit_code": proc.returncode}
            stdout, stderr = proc.stdout, proc.stderr
        except subprocess.TimeoutExpired:
            return {"kind": "run_command", "argv": intent["argv"],
                    "error": "timeout after 10s"}
        except OSError as e:
            return {"kind": "run_command", "argv": intent["argv"],
                    "error": f"spawn failed: {e}"}
        receipt = {"kind": "run_command", "argv": intent["argv"],
                   "stdout_ref": None, "stderr_ref": None, **exit_or_error}
        if stdout:
            receipt["stdout_ref"] = self._save_artifact(intent_id, "stdout", stdout)
            receipt["stdout_bytes"] = len(stdout.encode("utf-8"))
            receipt["stdout_preview"] = stdout[:256]
            receipt["stdout_truncated"] = len(stdout) > 256
        if stderr:
            receipt["stderr_ref"] = self._save_artifact(intent_id, "stderr", stderr)
            receipt["stderr_bytes"] = len(stderr.encode("utf-8"))
            receipt["stderr_preview"] = stderr[:256]
            receipt["stderr_truncated"] = len(stderr) > 256
        return receipt

    def _fetch_url(self, intent: dict, intent_id: str) -> dict:
        url = intent["url"]
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "harnessOS/0.2"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                status = resp.status
                data = resp.read(MAX_FETCH_BODY + 1)
        except Exception as e:  # noqa: BLE001 — errors become receipts, not crashes
            return {"kind": "fetch_url", "url": url, "error": str(e)}
        if len(data) > MAX_FETCH_BODY:
            return {"kind": "fetch_url", "url": url,
                    "error": "body exceeds 1MB cap"}
        receipt = {"kind": "fetch_url", "url": url, "status": status,
                   "bytes": len(data)}
        receipt.update(self._body_payload(intent_id, "fetch", data))
        return receipt

    def _body_payload(self, intent_id: str, label: str, data: bytes) -> dict:
        """Pass-by-reference rule (SPEC v2): bodies at or under INLINE_LIMIT
        stay inline; larger bodies are stored whole under artifacts/ and the
        receipt carries a handle — ref + preview, never the bytes."""
        if len(data) <= INLINE_LIMIT:
            return {"content": data.decode("utf-8", errors="replace"),
                    "bytes": len(data)}
        ref = f"artifacts/{intent_id}.{label}.txt"
        with open(os.path.join(self.workspace, ref), "wb") as f:
            f.write(data)
        return {"ref": ref, "bytes": len(data),
                "preview": data[:PREVIEW_CHARS].decode("utf-8",
                                                       errors="replace"),
                "truncated": True}

    def _save_artifact(self, intent_id: str, stream: str, content: str) -> str:
        ref = f"artifacts/{intent_id}.{stream}.txt"
        with open(os.path.join(self.workspace, ref), "w") as f:
            f.write(content)
        return ref
