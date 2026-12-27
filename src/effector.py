"""The effector: executes ADMITTED intents. Frozen contract: SPEC.md.

Admission is the caller's job — the agent loop journals the admission before
calling execute(). The effector never reads capabilities and never decides;
`read_roots` is configuration wired by the caller (which absolute paths it may
touch), not policy evaluation. SPEC v3 adds two more wired-as-configuration
enforcement points in the same spirit: `egress` (the compiled allow_domains
ACL checked before any fetch leaves the node) and `device_bus` (the SimBus,
or a real driver, behind the device.command/device.read contract).

Review fixes, in one place:
- TOTAL, like the monitor: an admitted intent that raises still yields an
  error receipt (`raised: true`), so an admission is never left without an
  effect record.
- Containment is checked on the RESOLVED path: a symlink inside the
  workspace cannot lead out of it.
- fetch_url follows redirects one hop at a time, each hop re-checked
  against the egress ACL, and records where the bytes actually came from.
- run_command runs without the harness's credential-bearing environment,
  in its own process group, and decodes output leniently.
- the eval gate fails closed on a missing or empty dataset.
"""

import json
import os
import signal
import subprocess
import urllib.error
import urllib.parse
import urllib.request

from protocol import (ARTIFACT_DIR, INLINE_LIMIT, PREVIEW_CHARS,
                      is_secret_env_name)

_SAFE_NAME = __import__("re").compile(r"[^A-Za-z0-9._@ +-]+")
MAX_FETCH_BODY = 1024 * 1024
MAX_FILE_READ = 16 * 1024 * 1024   # one read_file with no explicit length
COMMAND_TIMEOUT_S = 10
FETCH_TIMEOUT_S = 10
MAX_REDIRECTS = 5
_REDIRECT_CODES = (301, 302, 303, 307, 308)
_UA = {"User-Agent": "harnessOS/0.2"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are never followed implicitly: every hop is a
    reachability decision, so `_fetch_url` makes them one at a time."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _in_artifact_store(path) -> bool:
    if not isinstance(path, str):
        return False
    return path.replace("\\", "/").split("/", 1)[0] == ARTIFACT_DIR


def _count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and \
        value >= 0


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


class Effector:
    def __init__(self, workspace: str, read_roots=None, run_manager=None,
                 egress=None, device_bus=None, update_state=None,
                 env_passthrough=None, makedirs=True,
                 run_as_user=None, run_as_group=None,
                 execution_mode: str = "direct"):
        self.workspace = os.path.abspath(workspace)
        self.read_roots = [os.path.abspath(r) for r in (read_roots or [])]
        self.run_manager = run_manager
        self.egress = egress            # compiled ACL (dict) or None
        self.device_bus = device_bus    # SimBus or real driver, or None
        self.update_state = update_state  # A/B slot state path, or None
        self.run_as_user = run_as_user
        self.run_as_group = run_as_group
        self.execution_mode = execution_mode
        # environment variables a governed subprocess may see even though
        # their names look credential-bearing (an explicit operator grant)
        self.env_passthrough = set(env_passthrough or [])
        if makedirs:
            os.makedirs(self.workspace, exist_ok=True)
            os.makedirs(self.path_in_workspace(ARTIFACT_DIR), exist_ok=True)

    def _execution_context(self) -> dict:
        """Explicit execution-identity metadata recorded on run_command
        receipts (issue #3). Direct submits run under the caller's OS
        identity; worker-backed submits record the configured identity.
        Per-capability re-elevation is intentionally not enabled yet."""
        ctx = {
            "mode": self.execution_mode,
            "elevations": [],
        }
        if hasattr(os, "geteuid"):
            ctx["uid"] = os.geteuid()
        if hasattr(os, "getegid"):
            ctx["gid"] = os.getegid()
        if self.run_as_user is not None:
            ctx["run_as_user"] = self.run_as_user
        if self.run_as_group is not None:
            ctx["run_as_group"] = self.run_as_group
        return ctx

    # -- containment ------------------------------------------------------

    def _root(self) -> str:
        return os.path.realpath(self.workspace)

    @staticmethod
    def _under(path: str, root: str) -> bool:
        return path == root or path.startswith(root + os.sep)

    def path_in_workspace(self, relative: str) -> str:
        return os.path.join(self.workspace, relative)

    def resolve_readable(self, path):
        """Resolved absolute path inside the workspace, else under a
        configured read root — or None. Both sides are RESOLVED: the old
        check was lexical (abspath), so a symlink planted in the workspace
        led anywhere its target pointed."""
        if not isinstance(path, str) or not path:
            return None
        if path.startswith("/"):
            candidate = os.path.abspath(path)
        else:
            candidate = os.path.abspath(os.path.join(self.workspace, path))
        full = os.path.realpath(candidate)
        if self._under(full, self._root()):
            return full
        for root in self.read_roots:
            if self._under(full, os.path.realpath(root)):
                return full
        return None

    # -- dispatch ---------------------------------------------------------

    def execute(self, intent: dict, intent_id: str, run_id=None) -> dict:
        """Execute an admitted intent. TOTAL: whatever happens, a receipt
        comes back. `raised: true` marks a receipt synthesized from an
        exception — for a fenced effect that means the outcome is unknown
        (the effect may have happened), and the agent loop supersedes."""
        try:
            return self._execute(intent, intent_id, run_id)
        except Exception as e:  # noqa: BLE001 — totality is the contract
            kind = intent.get("kind") if isinstance(intent, dict) else None
            return {"kind": kind or "effect", "raised": True,
                    "error": f"{type(e).__name__}: {e}"}

    def _execute(self, intent: dict, intent_id: str, run_id=None) -> dict:
        if not isinstance(intent, dict):
            return {"kind": "effect", "error": "intent must be an object"}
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
        if kind == "device.command":
            return self._device_command(intent)
        if kind == "device.read":
            return self._device_read(intent)
        if kind == "update.apply":
            return self._update_apply(intent)
        if kind == "spawn_run":
            return self._spawn_run(intent, intent_id, run_id)
        if kind == "train.start":
            return self._train_start(intent, intent_id, run_id)
        if kind == "train.finetune":
            return self._train_finetune(intent, intent_id, run_id)
        if kind == "eval.run":
            return self._eval_run(intent, run_id)
        if kind == "model.infer":
            return self._model_infer(intent)
        if kind == "model.route":
            return self._model_route(intent)
        if kind == "memory.recall":
            return self._memory_recall(intent)
        if kind == "agent.negotiate":
            return self._agent_negotiate(intent)
        if kind == "agent.message":
            return {"kind": "agent_message",
                    "target_agent": intent["target_agent"],
                    "message": intent["message"]}
        if kind == "run.fork":
            return self._fork(intent)
        if kind == "package.install":
            return self._package_install(intent, run_id)
        if kind == "model.merge":
            return self._model_merge(intent, run_id)
        return {"kind": kind or "effect",
                "error": f"effector cannot execute intent kind: {kind!r}"}

    def _device_command(self, intent: dict) -> dict:
        if self.device_bus is None:
            return {"kind": "device_command",
                    "device": intent.get("device"),
                    "error": "no device bus attached"}
        return self.device_bus.command(intent.get("device"),
                                       intent.get("command"),
                                       intent.get("args") or {})

    def _device_read(self, intent: dict) -> dict:
        if self.device_bus is None:
            return {"kind": "device_read",
                    "device": intent.get("device"),
                    "error": "no device bus attached"}
        return self.device_bus.read(intent.get("device"),
                                    intent.get("reading"))

    def _update_apply(self, intent: dict) -> dict:
        if self.update_state is None:
            return {"kind": "update_apply",
                    "error": "no update state attached"}
        import selfupdate
        return selfupdate.apply_update(
            self.update_state, intent.get("manifest"),
            staging_dir=intent.get("staging_dir"))

    def _package_install(self, intent: dict, run_id) -> dict:
        if self.run_manager is None:
            return {"kind": "package_install",
                    "error": "no run manager attached"}
        try:
            result = self.run_manager.registry.install_package(
                intent["package"], installer_run_id=run_id or "unknown")
        except ValueError as e:
            return {"kind": "package_install", "error": str(e)}
        return {"kind": "package_install", "skill_id": result["skill_id"],
                "deduped": result["deduped"]}

    def _fork(self, intent: dict) -> dict:
        """Time travel: derive a new run from a prefix of an old one. The
        parent journal is never touched."""
        if self.run_manager is None:
            return {"kind": "fork", "error": "no run manager attached"}
        try:
            child_run_id = self.run_manager.fork(
                intent.get("source_run_id"), intent.get("from_seq"))
        except ValueError as e:
            return {"kind": "fork", "error": str(e)}
        return {"kind": "fork", "child_run_id": child_run_id}

    def _memory_recall(self, intent: dict) -> dict:
        """Gated recall over the derived memory index (M4-1)."""
        if self.run_manager is None:
            return {"kind": "memory_recall", "error": "no run manager attached"}
        from memory import MemoryIndex
        k = intent.get("k", 3)
        index = MemoryIndex(self.run_manager.runs_dir).rebuild()
        hits = index.search(intent["query"], int(k) if _count(k) else 3)
        return {"kind": "memory_recall", "query": intent["query"],
                "hits": hits}

    def _model_route(self, intent: dict) -> dict:
        """Composition by routing: first matching rule wins, default falls
        through. Fail-closed: a model that lost verification mid-flight is
        refused at runtime, not just at publish time."""
        registry = self.run_manager.registry
        router = registry.by_name(intent["router_name"])
        if router is None or router["kind"] != "router":
            return {"kind": "model_route",
                    "error": f"unknown router {intent['router_name']!r}"}
        x = float(intent["x"][0] if isinstance(intent["x"], list)
                  else intent["x"])
        target = None
        for rule in router["content"].get("rules", []):
            if x <= float(rule["if_x_max"]):
                target = rule["model_name"]
                break
        if target is None:
            target = router["content"].get("default")
        if target is None:
            return {"kind": "model_route",
                    "error": f"no rule matched x={x} and no default"}
        if registry.gate_status(target) != "verified":
            return {"kind": "model_route",
                    "error": f"model {target!r} quarantined"}
        resolved = self._resolve_weights(target)
        if resolved is None:
            return {"kind": "model_route",
                    "error": f"unknown model {target!r}"}
        weights, art = resolved
        y = weights["w"] * x + weights["b"]
        return {"kind": "model_route", "router_name": intent["router_name"],
                "routed_to": target, "x": x, "y": y,
                "artifact_id": art["artifact_id"]}

    def _train_finetune(self, intent: dict, intent_id: str, run_id) -> dict:
        """Incremental training: start from the parent's weights, publish an
        adapter lineage-linked to it. The parent is never mutated."""
        if self.run_manager is None:
            return {"kind": "train_finetune",
                    "error": "no run manager attached"}
        parent = self.run_manager.registry.by_name(intent.get("parent_name"))
        if parent is None or parent["kind"] not in ("model", "adapter"):
            return {"kind": "train_finetune",
                    "error": f"unknown parent {intent.get('parent_name')!r}"}
        dataset = self.run_manager.registry.by_name(intent["dataset_name"])
        if dataset is None:
            return {"kind": "train_finetune",
                    "error": f"unknown dataset {intent['dataset_name']!r}"}
        train_run_id = self.run_manager.submit_train(
            parent_run_id=run_id or "unknown",
            intent_id=intent_id,
            train_spec={"input_dim": 1, "layers": [{"kind": "linear",
                                                    "units": 1}], "seed": 7},
            model_name=intent["adapter_name"],
            dataset_name=intent["dataset_name"],
            dataset_rows=dataset["content"]["rows"],
            epochs=int(intent.get("epochs", 50)),
            lr=float(intent.get("lr", 0.05)),
            checkpoint_every=int(intent.get("checkpoint_every", 10)),
            suite_name=intent.get("suite_name"),
            adapter_name=intent["adapter_name"],
            parent_id=parent["artifact_id"],
            init_weights=dict(parent["content"]["weights"]))
        return {"kind": "train_finetune", "train_run_id": train_run_id}

    def _resolve_weights(self, name: str):
        """Model or adapter -> effective weights (adapters carry their own)."""
        art = self.run_manager.registry.by_name(name)
        if art is None or art["kind"] not in ("model", "adapter"):
            return None
        return art["content"]["weights"], art

    def _eval_run(self, intent: dict, run_id) -> dict:
        registry = self.run_manager.registry
        model = registry.by_name(intent["model_name"])
        suite = registry.by_name(intent["suite_name"])
        if model is None or model["kind"] not in ("model", "adapter"):
            return {"kind": "eval_run",
                    "error": f"unknown model {intent['model_name']!r}"}
        if suite is None or suite["kind"] != "eval_suite":
            return {"kind": "eval_run",
                    "error": f"unknown suite {intent['suite_name']!r}"}
        weights = model["content"]["weights"]
        results = []
        import hashlib as _hl
        from protocol import canonicalize as _canon
        # O6: pin the eval to the exact datasets it measured, so a dataset
        # silently changing after publication is detectable
        dataset_sha256s = {}
        for check in suite["content"]["checks"]:
            ds = registry.by_name(check["dataset_name"])
            rows = (ds["content"].get("rows") or []) if ds else []
            if not rows:
                # Fail closed (review fix): a missing or empty dataset used
                # to yield max_error 0.0 — a vacuous pass that could flip a
                # model to `verified`.
                results.append({
                    "dataset_name": check["dataset_name"],
                    "max_error": None, "threshold": check["max_error"],
                    "passed": False,
                    "error": "dataset missing or empty"})
                continue
            max_err = max(
                (abs(weights["w"] * float(row["x"][0]) + weights["b"]
                     - float(row["y"])) for row in rows),
                default=0.0)
            results.append({
                "dataset_name": check["dataset_name"],
                "max_error": max_err,
                "threshold": check["max_error"],
                "passed": max_err <= check["max_error"]})
            dataset_sha256s[check["dataset_name"]] = "sha256:" + _hl.sha256(
                _canon(ds["content"])).hexdigest()
        report = {"model_id": model["artifact_id"],
                  "suite_name": intent["suite_name"],
                  "results": results,
                  "dataset_sha256s": dataset_sha256s,
                  "passed": all(r["passed"] for r in results)}
        report["content_sha256"] = "sha256:" + _hl.sha256(
            json.dumps(report, sort_keys=True).encode("utf-8")).hexdigest()
        registered = registry.register(
            "eval_report",
            f"{intent['model_name']}.{intent['suite_name']}.report",
            report, created_by=run_id or "unknown",
            parents=[model["artifact_id"], suite["artifact_id"]])
        # M9-2 unification: the gate verdict is itself a verified/rejected
        # fact in the ledger, so gate_status reads facts like every other
        # verified claim
        registry.register(
            "fact", f"fact:model-gate:{intent['model_name']}:"
                    f"{intent['suite_name']}",
            {"claim_kind": "model-gate", "model_id": model["artifact_id"],
             "model_name": intent["model_name"],
             "suite_name": intent["suite_name"],
             "dataset_sha256s": dataset_sha256s,
             "passed": report["passed"]},
            created_by=run_id or "unknown",
            parents=[model["artifact_id"]])
        return {"kind": "eval_run", "model_name": intent["model_name"],
                "passed": report["passed"],
                "report_id": registered["artifact_id"]}

    def _model_infer(self, intent: dict) -> dict:
        resolved = self._resolve_weights(intent["model_name"])
        if resolved is None:
            return {"kind": "model_infer",
                    "error": f"unknown model {intent['model_name']!r}"}
        weights, art = resolved
        x = float(intent["x"][0] if isinstance(intent["x"], list)
                  else intent["x"])
        y = weights["w"] * x + weights["b"]
        return {"kind": "model_infer", "model_name": intent["model_name"],
                "x": x, "y": y, "artifact_id": art["artifact_id"]}

    def _train_start(self, intent: dict, intent_id: str, run_id) -> dict:
        """Admitted training: submit a governed, resumable TrainJob."""
        if self.run_manager is None:
            return {"kind": "train_start", "error": "no run manager attached"}
        dataset = self.run_manager.registry.by_name(intent["dataset_name"])
        if dataset is None:
            return {"kind": "train_start",
                    "error": f"unknown dataset {intent['dataset_name']!r}"}
        train_run_id = self.run_manager.submit_train(
            parent_run_id=run_id or "unknown",
            intent_id=intent_id,
            train_spec=intent["spec"],
            model_name=intent["model_name"],
            dataset_name=intent["dataset_name"],
            dataset_rows=dataset["content"]["rows"],
            epochs=int(intent.get("epochs", 50)),
            lr=float(intent.get("lr", 0.05)),
            checkpoint_every=int(intent.get("checkpoint_every", 10)),
            suite_name=intent.get("suite_name"))
        return {"kind": "train_start", "train_run_id": train_run_id}

    def _agent_negotiate(self, intent: dict) -> dict:
        """Journal the negotiation in the target agent's system journal."""
        # For now, negotiation is journaled in the system journal and
        # resolved by the caller (the proposing agent's own journal)
        return {"kind": "agent_negotiate",
                "target_agent": intent["target_agent"],
                "task_description": intent.get("task_description", ""),
                "accepted": True}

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

    # -- files ------------------------------------------------------------

    def _write_file(self, intent: dict) -> dict:
        path = intent.get("path")
        if not isinstance(path, str) or not path:
            return {"kind": "write_file", "error": "requires a non-empty path"}
        if _in_artifact_store(path):
            # second lock on the monitor's: the handle store is the
            # effector's, never the agent's to rewrite
            return {"kind": "write_file", "path": path,
                    "error": "the artifact store is read-only for agents"}
        content = intent.get("content", "")
        if not isinstance(content, str):
            return {"kind": "write_file", "path": path,
                    "error": "content must be a string"}
        full = os.path.realpath(os.path.join(self.workspace, path))
        if not self._under(full, self._root()):
            return {"kind": "write_file", "path": path,
                    "error": "path escapes workspace"}
        data = content.encode("utf-8")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        # durable before the receipt that records it: write, fsync, rename
        tmp = full + ".harness-tmp"
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, full)
        return {"kind": "write_file", "path": path,
                "bytes_written": len(data)}

    def _read_file(self, intent: dict, intent_id: str) -> dict:
        path = intent.get("path")
        full = self.resolve_readable(path)
        if full is None:
            return {"kind": "read_file", "path": path,
                    "error": "path outside workspace and read roots"}
        if not os.path.isfile(full):
            return {"kind": "read_file", "path": path, "error": "not a file"}
        offset = intent.get("offset")
        length = intent.get("length")
        for name, value in (("offset", offset), ("length", length)):
            if value is not None and not _count(value):
                return {"kind": "read_file", "path": path,
                        "error": f"{name} must be a non-negative integer"}
        with open(full, "rb") as f:
            f.seek(offset or 0)
            cap = int(length) if length else MAX_FILE_READ
            data = f.read(cap + (1 if not length else 0))
        clipped = not length and len(data) > MAX_FILE_READ
        if clipped:
            data = data[:MAX_FILE_READ]
        receipt = {"kind": "read_file", "path": path, "offset": offset or 0,
                   "bytes_read": len(data)}
        if clipped:
            receipt["clipped"] = MAX_FILE_READ
        receipt.update(self._body_payload(intent_id, "content", data))
        return receipt

    def _list_dir(self, intent: dict) -> dict:
        rel = intent.get("path") or ""
        full = self.resolve_readable(rel) if rel else self._root()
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

    # -- processes --------------------------------------------------------

    def _child_env(self) -> dict:
        """The harness environment minus credential-bearing variables
        (review fix: an allowlisted command inherited HARNESSOS_API_KEY
        and could print it into its own receipt)."""
        return {k: v for k, v in os.environ.items()
                if k in self.env_passthrough or not is_secret_env_name(k)}

    @staticmethod
    def _kill_tree(proc) -> None:
        """Kill the command AND whatever it spawned. The old 10s timeout
        killed only the direct child: a background grandchild survived,
        and on win32 the pipes it held kept communicate() blocked."""
        try:
            if os.name != "nt":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except (ProcessLookupError, PermissionError):
            pass
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass

    def _run_command(self, intent: dict, intent_id: str) -> dict:
        argv = intent.get("argv")
        if not isinstance(argv, list) or not argv or \
                not all(isinstance(a, str) for a in argv):
            return {"kind": "run_command",
                    "error": "run_command requires a non-empty argv of strings"}
        exec_ctx = self._execution_context()
        popen_kwargs = {
            "cwd": self.workspace,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "env": self._child_env(),
            "start_new_session": (os.name != "nt"),
        }
        if os.name != "nt":
            if self.run_as_user is not None:
                popen_kwargs["user"] = self.run_as_user
            if self.run_as_group is not None:
                popen_kwargs["group"] = self.run_as_group
        try:
            proc = subprocess.Popen(argv, **popen_kwargs)
        except OSError as e:
            return {"kind": "run_command", "argv": argv,
                    "execution_context": exec_ctx,
                    "error": f"spawn failed: {e}"}
        try:
            out_b, err_b = proc.communicate(timeout=COMMAND_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            self._kill_tree(proc)
            try:
                out_b, err_b = proc.communicate(timeout=2)
            except (subprocess.TimeoutExpired, OSError, ValueError):
                out_b, err_b = b"", b""
            return {"kind": "run_command", "argv": argv,
                    "execution_context": exec_ctx,
                    "error": f"timeout after {COMMAND_TIMEOUT_S}s"}
        # lenient UTF-8: undecodable output used to raise out of the
        # effector AFTER the command had already run
        stdout, stderr = _text(out_b or b""), _text(err_b or b"")
        receipt = {"kind": "run_command", "argv": argv,
                   "stdout_ref": None, "stderr_ref": None,
                   "exit_code": proc.returncode,
                   "execution_context": exec_ctx}
        if stdout:
            receipt["stdout_ref"] = self._save_artifact(intent_id, "stdout", stdout)
            receipt["stdout_bytes"] = len(stdout.encode("utf-8"))
            receipt["stdout_preview"] = stdout[:PREVIEW_CHARS]
            receipt["stdout_truncated"] = len(stdout) > PREVIEW_CHARS
        if stderr:
            receipt["stderr_ref"] = self._save_artifact(intent_id, "stderr", stderr)
            receipt["stderr_bytes"] = len(stderr.encode("utf-8"))
            receipt["stderr_preview"] = stderr[:PREVIEW_CHARS]
            receipt["stderr_truncated"] = len(stderr) > PREVIEW_CHARS
        return receipt

    # -- network ----------------------------------------------------------

    def _hop_allowed(self, url) -> tuple:
        if self.egress is None:
            return False, "no egress ACL is compiled for this run"
        from egress import url_allowed
        return url_allowed(self.egress, url)

    def may_fetch(self, url) -> bool:
        """True when the compiled egress grant covers this URL (False
        whenever no ACL is compiled: reachability is granted, never
        assumed)."""
        ok, _ = self._hop_allowed(url)
        return bool(ok)

    @staticmethod
    def _file_stem(intent_id: str) -> str:
        """An intent id reduced to a safe file-name stem. Ids name
        artifacts; whatever characters one carries, the stem stays a
        single path component."""
        return _SAFE_NAME.sub("_", str(intent_id)) or "effect"

    def _fetch_url(self, intent: dict, intent_id: str) -> dict:
        url = intent.get("url")
        if not isinstance(url, str) or not url:
            return {"kind": "fetch_url", "error": "requires a url"}
        if self.egress is not None:
            # SPEC v3: the compiled grant, enforced at the enforcement
            # point. The monitor already decided; this closes the gap
            # between "allowed to ask" and "able to reach".
            from egress import url_allowed
            ok, reason = url_allowed(self.egress, url)
            if not ok:
                return {"kind": "fetch_url", "url": url,
                        "error": f"egress: {reason}"}
        # Redirects are followed one hop at a time and every hop is checked
        # against the same grant (review fix: urllib used to follow them
        # silently, so an allowlisted host could aim the fetch at any
        # other host, and the journal recorded only the original URL).
        opener = urllib.request.build_opener(_NoRedirect)
        redirects = []
        current = url
        data = status = None
        for _ in range(MAX_REDIRECTS + 1):
            req = urllib.request.Request(current, headers=dict(_UA))
            try:
                with opener.open(req, timeout=FETCH_TIMEOUT_S) as resp:
                    status = resp.status
                    data = resp.read(MAX_FETCH_BODY + 1)
                break
            except urllib.error.HTTPError as e:
                location = e.headers.get("Location") if e.headers else None
                message = str(e)
                try:
                    e.close()
                except Exception:  # noqa: BLE001
                    pass
                if e.code not in _REDIRECT_CODES or not location:
                    return self._fetch_error(url, current, redirects, message)
                target = urllib.parse.urljoin(current, location)
                redirects.append(target)
                ok, reason = self._hop_allowed(target)
                if not ok:
                    return self._fetch_error(
                        url, current, redirects,
                        f"redirect to {target} refused: {reason}")
                if len(redirects) > MAX_REDIRECTS:
                    return self._fetch_error(url, current, redirects,
                                             "too many redirects")
                current = target
            except Exception as e:  # noqa: BLE001 — errors become receipts
                return self._fetch_error(url, current, redirects, str(e))
        if len(data) > MAX_FETCH_BODY:
            return self._fetch_error(url, current, redirects,
                                     "body exceeds 1MB cap")
        receipt = {"kind": "fetch_url", "url": url, "status": status,
                   "bytes": len(data)}
        if redirects:
            # provenance is where the bytes came from, not where they were asked for
            receipt["final_url"] = current
            receipt["redirects"] = redirects
        receipt.update(self._body_payload(intent_id, "fetch", data))
        return receipt

    @staticmethod
    def _fetch_error(url, current, redirects, message) -> dict:
        receipt = {"kind": "fetch_url", "url": url, "error": message}
        if redirects:
            receipt["final_url"] = current
            receipt["redirects"] = list(redirects)
        return receipt

    def reobserve(self, source_kind: str, source_ref: str):
        """Re-observation for the believe pipe's spot_reexec verifier (M5-1).
        Returns content text or None. Bound by the SAME grant as the
        original effect: a web re-observation must pass the egress ACL
        (redirects are never followed here), an external file must lie
        under a configured read root."""
        if source_kind == "web":
            if not isinstance(source_ref, str):
                return None
            ok, _ = self._hop_allowed(source_ref) if self.egress is not None \
                else (True, "")
            if not ok:
                return None
            try:
                opener = urllib.request.build_opener(_NoRedirect)
                req = urllib.request.Request(source_ref, headers=dict(_UA))
                with opener.open(req, timeout=FETCH_TIMEOUT_S) as resp:
                    return _text(resp.read(MAX_FETCH_BODY + 1))
            except Exception:  # noqa: BLE001 — verifier handles failures
                return None
        if source_kind == "file-external":
            resolved = self._resolve_readable_external(source_ref)
            if resolved is None:
                return None
            try:
                with open(resolved, "rb") as f:
                    return _text(f.read(MAX_FETCH_BODY + 1))
            except OSError:
                return None
        if source_kind == "sensor" and self.device_bus is not None:
            # re-observation for the cross-sensor verifier: read the
            # declared partner directly from the bus, never from the claim
            device, _, reading = source_ref.partition(".")
            device_def = self.device_bus.device(device)
            cross = (device_def or {}).get("cross_check") or {}
            partner_value = self.device_bus.paired_value(device, reading)
            if partner_value is None:
                return None
            return json.dumps({"value": partner_value,
                               "tolerance": cross.get("tolerance")})
        return None

    def _resolve_readable_external(self, path):
        """An absolute path under a configured read root (resolved), or None."""
        if not isinstance(path, str) or not path.startswith("/"):
            return None
        full = os.path.realpath(path)
        for root in self.read_roots:
            if self._under(full, os.path.realpath(root)):
                return full
        return None

    def _body_payload(self, intent_id: str, label: str, data: bytes) -> dict:
        """Pass-by-reference rule (SPEC v2): bodies at or under INLINE_LIMIT
        stay inline; larger bodies are stored whole under artifacts/ and the
        receipt carries a handle — ref + preview, never the bytes."""
        if len(data) <= INLINE_LIMIT:
            return {"content": _text(data),
                    "bytes": len(data)}
        ref = f"{ARTIFACT_DIR}/{self._file_stem(intent_id)}.{label}.txt"
        with open(self.path_in_workspace(ref), "wb") as f:
            f.write(data)
        return {"ref": ref, "bytes": len(data),
                "preview": data[:PREVIEW_CHARS].decode("utf-8",
                                                       errors="replace"),
                "truncated": True}

    def _save_artifact(self, intent_id: str, stream: str, content: str) -> str:
        ref = f"{ARTIFACT_DIR}/{self._file_stem(intent_id)}.{stream}.txt"
        with open(self.path_in_workspace(ref), "w", encoding="utf-8") as f:
            f.write(content)
        return ref

    def _model_merge(self, intent: dict, run_id) -> dict:
        """M10-4: weighted linear soup of verified adapters."""
        if self.run_manager is None:
            return {"kind": "model_merge", "error": "no run manager"}
        registry = self.run_manager.registry
        adapters = []
        for name in intent.get("adapter_names") or []:
            art = registry.by_name(name)
            if art is None or art["kind"] not in ("model", "adapter"):
                return {"kind": "model_merge",
                        "error": f"unknown model {name!r}"}
            adapters.append(art)
        n = len(adapters)
        weights = [float(w) for w in intent.get("weights", [1.0 / n] * n)]
        total = sum(weights)
        if n == 0 or len(weights) != n or total == 0:
            return {"kind": "model_merge",
                    "error": "weights must be one non-zero-sum number per adapter"}
        merged_w = sum(a["content"]["weights"]["w"] * w / total
                       for a, w in zip(adapters, weights))
        merged_b = sum(a["content"]["weights"]["b"] * w / total
                       for a, w in zip(adapters, weights))
        parents = [a["artifact_id"] for a in adapters]
        registered = registry.register(
            "model", intent["merged_name"],
            {"weights": {"w": merged_w, "b": merged_b},
             "spec": intent.get("spec", {}), "dataset_name": "merged"},
            created_by=run_id or "unknown", parents=parents,
            gate={"suite_name": intent["suite_name"]}
            if intent.get("suite_name") else None)
        return {"kind": "model_merge",
                "merged_name": intent["merged_name"],
                "artifact_id": registered["artifact_id"]}
