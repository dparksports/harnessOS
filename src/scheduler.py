"""The scheduler: RunManager with its own system journal (M1).

The OS journals itself with the same Ledger class — sched.* records form the
authority trail for every run the system executes. Per-run journals stay
single-writer; appends to the shared system journal are serialized by a lock
inside RunManager.
"""

import os
import threading
from concurrent.futures import ThreadPoolExecutor

from agent import Agent
from ledger import Ledger
from model import CannedModel
from protocol import SCHED_COMPLETED, SCHED_DEQUEUED, SCHED_ENQUEUED


class RunSpec:
    def __init__(self, goal, capabilities, model=None, steps=None, run_id=None,
                 clock=None, max_turns=20, max_total_tokens=None):
        if model is None and steps is None:
            raise ValueError("RunSpec needs a model or canned steps")
        self.goal = goal
        self.capabilities = capabilities or {}
        self.model = model if model is not None else CannedModel(steps)
        self.run_id = run_id
        self.clock = clock
        self.max_turns = max_turns
        self.max_total_tokens = max_total_tokens
        self.parent_run_id = None


class RunManager:
    """Submits and executes runs; every decision lands in the system journal.

    Dynamic submissions (a run spawning a child mid-execution) are picked up
    by the run_all() loop until the queue drains.
    """

    def __init__(self, runs_dir, max_workers=1):
        self.runs_dir = os.path.abspath(runs_dir)
        os.makedirs(self.runs_dir, exist_ok=True)
        self.sysj = Ledger(os.path.join(self.runs_dir, "system.journal.jsonl"))
        self.max_workers = max_workers
        self._lock = threading.Lock()
        self._counter = 0
        self._queue = []
        self._sysj_open = False

    def _ensure_open(self):
        if not self._sysj_open:
            self.sysj.open()
            self._sysj_open = True

    def submit(self, spec: RunSpec) -> str:
        with self._lock:
            self._ensure_open()
            if spec.run_id is None:
                self._counter += 1
                spec.run_id = f"run-{self._counter}"
            payload = {"run_id": spec.run_id, "goal": spec.goal}
            if spec.parent_run_id:
                payload["parent_run_id"] = spec.parent_run_id
            self.sysj.append(SCHED_ENQUEUED, payload)
            self._queue.append(spec)
            return spec.run_id

    def submit_child(self, parent_run_id, intent_id, child_goal, child_steps,
                     child_capabilities, max_total_tokens=None) -> str:
        """Fan-out: build a child spec with narrowed capabilities. Children
        never inherit allow_spawn — stripped here, denied by the monitor."""
        caps = dict(child_capabilities or {})
        caps.pop("allow_spawn", None)
        spec = RunSpec(goal=child_goal, capabilities=caps,
                       steps=child_steps,
                       run_id=f"{parent_run_id}.child-{intent_id}",
                       max_total_tokens=max_total_tokens)
        spec.parent_run_id = parent_run_id
        return self.submit(spec)

    def drain(self) -> dict:
        """Execute any queued work (including dynamic submissions) to completion."""
        return self.run_all()

    def _execute(self, spec: RunSpec) -> str:
        with self._lock:
            self.sysj.append(SCHED_DEQUEUED, {
                "run_id": spec.run_id,
                "worker": threading.current_thread().name})
        run_dir = os.path.join(self.runs_dir, spec.run_id)
        agent = Agent(
            journal_path=os.path.join(run_dir, "journal.jsonl"),
            run_id=spec.run_id,
            goal=spec.goal,
            capabilities=spec.capabilities,
            model=spec.model,
            workspace=os.path.join(run_dir, "workspace"),
            clock=spec.clock,
            max_turns=spec.max_turns,
            max_total_tokens=spec.max_total_tokens,
            read_roots=spec.capabilities.get("allow_read_paths") or [],
            run_manager=self)
        try:
            finished = agent.run()
            answer = finished["payload"]["answer"]
            outcome = ("budget_exhausted" if "budget" in answer else "finished")
        except Exception as e:  # noqa: BLE001 — failure isolation is the point
            answer = f"{type(e).__name__}: {e}"
            outcome = "failed"
        tokens_in = tokens_out = 0
        for rec in agent.journal.records:
            if rec["type"] == "model.turn":
                usage = rec["payload"].get("usage") or {}
                tokens_in += int(usage.get("input_tokens") or 0)
                tokens_out += int(usage.get("output_tokens") or 0)
        with self._lock:
            self.sysj.append(SCHED_COMPLETED, {
                "run_id": spec.run_id, "outcome": outcome,
                "answer": answer[:80],
                "tokens_in": tokens_in, "tokens_out": tokens_out})
        return outcome

    def run_all(self, max_workers=None) -> dict:
        """Execute the queue until it drains, including dynamic submissions."""
        with self._lock:
            self._ensure_open()
        workers = max_workers or self.max_workers
        outcomes = {}
        try:
            if workers <= 1:
                while True:
                    with self._lock:
                        pending, self._queue = self._queue, []
                    if not pending:
                        break
                    for spec in pending:
                        outcomes[spec.run_id] = self._execute(spec)
            else:
                with ThreadPoolExecutor(max_workers=workers,
                                        thread_name_prefix="worker") as pool:
                    while True:
                        with self._lock:
                            pending, self._queue = self._queue, []
                        if not pending:
                            break
                        futures = [pool.submit(self._execute, s)
                                   for s in pending]
                        for f in futures:
                            f.result()
            with self._lock:
                for rec in self.sysj.records:
                    if rec["type"] == SCHED_COMPLETED:
                        outcomes[rec["payload"]["run_id"]] = \
                            rec["payload"]["outcome"]
            return outcomes
        finally:
            pass

    def close(self):
        if self._sysj_open:
            self.sysj.close()
            self._sysj_open = False
