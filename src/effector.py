"""The effector: executes ADMITTED intents. Frozen contract: SPEC.md.

Admission is the caller's job — the agent loop journals the admission before
calling execute(). The effector never reads capabilities and never decides.
"""

import os
import subprocess


class Effector:
    def __init__(self, workspace: str):
        self.workspace = os.path.abspath(workspace)
        os.makedirs(self.workspace, exist_ok=True)
        os.makedirs(os.path.join(self.workspace, "artifacts"), exist_ok=True)

    def execute(self, intent: dict, intent_id: str) -> dict:
        kind = intent.get("kind")
        if kind == "write_file":
            return self._write_file(intent)
        if kind == "run_command":
            return self._run_command(intent, intent_id)
        raise ValueError(f"effector cannot execute intent kind: {kind!r}")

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

    def _run_command(self, intent: dict, intent_id: str) -> dict:
        stdout_ref = stderr_ref = None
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

        if stdout:
            stdout_ref = self._save_artifact(intent_id, "stdout", stdout)
        if stderr:
            stderr_ref = self._save_artifact(intent_id, "stderr", stderr)
        return {"kind": "run_command", "argv": intent["argv"],
                "stdout_ref": stdout_ref, "stderr_ref": stderr_ref,
                **exit_or_error}

    def _save_artifact(self, intent_id: str, stream: str, content: str) -> str:
        ref = f"artifacts/{intent_id}.{stream}.txt"
        with open(os.path.join(self.workspace, ref), "w") as f:
            f.write(content)
        return ref
