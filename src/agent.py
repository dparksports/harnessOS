"""The agent loop: context -> model -> intent -> monitor -> effect, all journaled.

The loop never executes an effect without journaling the admission first, and
never touches the filesystem except through the effector. Resume = replay the
journal, reprocess dangling work, continue at the next model turn.
"""

import json

from context import build_context
from effector import Effector
from ledger import Ledger
from model import estimate_tokens
from monitor import decide
from protocol import (
    EFFECT_EXECUTED, INTENT_ADMITTED, INTENT_DENIED, INTENT_PROPOSED,
    MODEL_TURN, RUN_FINISHED, RUN_RESUMED, RUN_SPAWNED, RUN_STARTED,
)


class Agent:
    def __init__(self, journal_path, run_id, goal, capabilities, model,
                 workspace, clock=None, max_turns=20, max_total_tokens=None,
                 read_roots=None, run_manager=None):
        self.run_id = run_id
        self.goal = goal
        self.capabilities = capabilities
        self.model = model
        self.max_turns = max_turns
        self.max_total_tokens = max_total_tokens
        self.run_manager = run_manager
        self.journal = Ledger(journal_path, clock=clock)
        self.effector = Effector(workspace, read_roots=read_roots,
                                 run_manager=run_manager)

    def run(self) -> dict:
        """Run (or resume) to completion; returns the run.finished record."""
        self.journal.open()
        try:
            clock = self.journal.clock
            if hasattr(clock, "bind"):
                clock.bind(self.journal)
            state = self._replay()
            if state["finished"] is not None:
                return state["finished"]

            if state["started"] is None:
                self.journal.append(RUN_STARTED, {
                    "run_id": self.run_id, "goal": self.goal,
                    "capabilities": self.capabilities,
                })
            else:
                self.journal.append(RUN_RESUMED, {
                    "run_id": self.run_id,
                    "from_seq": self.journal.cursor - 1,
                })

            # Reprocess dangling work left by a crash (SPEC.md resume semantics)
            if state["pending_intent"] is not None:
                pending = state["pending_intent"]
                self._process_intent(pending["intent"], pending["intent_id"])
            elif state["admitted_not_executed"] is not None:
                dangling = state["admitted_not_executed"]
                receipt = self.effector.execute(dangling["intent"],
                                                dangling["intent_id"])
                self.journal.append(EFFECT_EXECUTED, {
                    "run_id": self.run_id,
                    "intent_id": dangling["intent_id"],
                    "receipt": receipt,
                })

            index = state["model_turns"]
            cumulative = state["cumulative_tokens"]
            while True:
                if self.run_manager is not None:
                    # Refresh the registry-derived capability view each turn
                    # (models created by this run become usable — M3-3).
                    self.capabilities = dict(self.capabilities)
                    self.capabilities["model_access"] = \
                        self.run_manager.model_access_for(self.run_id)
                    self.capabilities["skill_required"] = \
                        self.run_manager.skill_requirements_for()
                memory_hits = None
                if self.capabilities.get("allow_memory") and \
                        self.run_manager is not None:
                    # Recall is a gated syscall: proposed, decided, journaled.
                    receipt = self._process_intent(
                        {"kind": "memory.recall", "query": self.goal},
                        f"recall-{index}")
                    if receipt:
                        memory_hits = receipt.get("hits")
                if index >= self.max_turns:
                    return self.journal.append(RUN_FINISHED, {
                        "run_id": self.run_id,
                        "answer": "turn budget exhausted"})
                context_text = build_context(self.journal.records, self.goal,
                                             self.capabilities,
                                             memory_hits=memory_hits)
                projected = cumulative + estimate_tokens(context_text)
                if self.max_total_tokens is not None and \
                        projected > self.max_total_tokens:
                    return self.journal.append(RUN_FINISHED, {
                        "run_id": self.run_id, "answer": "budget exhausted"})
                response = self.model.turn(index, context_text)
                usage = self._usage_for(context_text, response)
                cumulative += usage["input_tokens"] + usage["output_tokens"]
                self.journal.append(MODEL_TURN, {
                    "run_id": self.run_id, "index": index, "response": response,
                    "context": context_text, "usage": usage,
                })
                if response.get("kind") == "intent":
                    intent_id = f"intent-{index + 1}"
                    self._process_intent(response["intent"], intent_id)
                    index += 1
                elif response.get("kind") == "final":
                    return self.journal.append(RUN_FINISHED, {
                        "run_id": self.run_id, "answer": response["answer"],
                    })
                else:
                    raise ValueError(
                        f"model returned unknown response kind: {response!r}")
        finally:
            self.journal.close()

    def _process_intent(self, intent: dict, intent_id: str) -> dict:
        """Propose -> decide -> journal -> (execute -> journal). Returns the
        receipt when admitted, None when denied. Every intent — outer or
        skill-inner — is journaled through here."""
        self.journal.append(INTENT_PROPOSED, {
            "run_id": self.run_id, "intent_id": intent_id, "intent": intent,
        })
        decision = decide(intent, self.capabilities)
        if decision["decision"] == "admit":
            self.journal.append(INTENT_ADMITTED, {
                "run_id": self.run_id, "intent_id": intent_id,
                "capability": decision["capability"],
                "reason": decision["reason"],
            })
            if intent.get("kind") == "skill.run":
                # Skills expand inline: inner steps are journaled intents.
                receipt = self._execute_skill(intent, intent_id)
            else:
                receipt = self.effector.execute(intent, intent_id,
                                                run_id=self.run_id)
            self.journal.append(EFFECT_EXECUTED, {
                "run_id": self.run_id, "intent_id": intent_id,
                "receipt": receipt,
            })
            if receipt.get("kind") == "spawn_run":
                self.journal.append(RUN_SPAWNED, {
                    "run_id": self.run_id,
                    "child_run_id": receipt["child_run_id"],
                    "child_goal": intent["child_goal"]})
            return receipt
        self.journal.append(INTENT_DENIED, {
            "run_id": self.run_id, "intent_id": intent_id,
            "reason": decision["reason"],
        })
        return None

    def _execute_skill(self, intent: dict, intent_id: str) -> dict:
        """Skills are macros: every inner step goes through the same
        propose -> decide -> execute pipeline, never around it (M4-3)."""
        if self.run_manager is None:
            return {"kind": "skill_run", "error": "no run manager attached"}
        skill = self.run_manager.registry.by_name(intent["skill_name"])
        if skill is None or skill["kind"] != "skill":
            return {"kind": "skill_run",
                    "error": f"unknown skill {intent['skill_name']!r}"}
        params = intent.get("params") or {}
        missing = [p for p in skill["content"].get("params", [])
                   if p not in params]
        if missing:
            return {"kind": "skill_run",
                    "error": f"missing params: {missing}"}
        executed = 0
        for i, step in enumerate(skill["content"]["steps"]):
            text = json.dumps(step)
            for name, value in params.items():
                text = text.replace("{{%s}}" % name, str(value))
            inner = json.loads(text)
            inner_id = f"skill-{intent['skill_name']}.{i + 1}"
            if inner.get("kind") == "final":
                return {"kind": "skill_run", "steps_executed": executed,
                        "answer": inner.get("answer")}
            receipt = self._process_intent(inner["intent"], inner_id)
            if receipt is None:
                return {"kind": "skill_run",
                        "error": f"inner step {i + 1} denied",
                        "steps_executed": executed}
            executed += 1
        return {"kind": "skill_run", "steps_executed": executed}
        self.journal.append(INTENT_DENIED, {
            "run_id": self.run_id, "intent_id": intent_id,
            "reason": decision["reason"],
        })
        return None

    def _usage_for(self, context_text, response) -> dict:
        """Provider-reported usage when available, else the deterministic
        estimate. Keys are never secrets — config lives outside the journal."""
        reported = getattr(self.model, "last_usage", None)
        if reported and reported.get("input_tokens") is not None:
            return {"input_tokens": int(reported["input_tokens"]),
                    "output_tokens": int(reported.get("output_tokens") or 0)}
        return {"input_tokens": estimate_tokens(context_text),
                "output_tokens": estimate_tokens(
                    json.dumps(response, sort_keys=True))}

    def _replay(self) -> dict:
        started = finished = None
        model_turns = 0
        cumulative_tokens = 0
        last_proposed = None        # intent.proposed awaiting a decision
        admitted_not_executed = None  # decided admit awaiting its effect
        for rec in self.journal.records:
            rtype, payload = rec["type"], rec["payload"]
            if payload.get("run_id") != self.run_id:
                continue
            if rtype == RUN_STARTED:
                started = rec
            elif rtype == RUN_FINISHED:
                finished = rec
            elif rtype == MODEL_TURN:
                model_turns += 1
                usage = payload.get("usage") or {}
                cumulative_tokens += int(usage.get("input_tokens") or 0) \
                    + int(usage.get("output_tokens") or 0)
            elif rtype == INTENT_PROPOSED:
                last_proposed = payload
            elif rtype == INTENT_ADMITTED:
                admitted_not_executed = {
                    "intent_id": payload["intent_id"],
                    "intent": last_proposed["intent"],
                }
                last_proposed = None
            elif rtype == INTENT_DENIED:
                last_proposed = None
            elif rtype == EFFECT_EXECUTED:
                admitted_not_executed = None
        return {
            "started": started, "finished": finished,
            "model_turns": model_turns,
            "cumulative_tokens": cumulative_tokens,
            "pending_intent": last_proposed,
            "admitted_not_executed": admitted_not_executed,
        }
