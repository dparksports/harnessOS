"""The agent loop: context -> model -> intent -> monitor -> effect, all journaled.

The loop never executes an effect without journaling the admission first, and
never touches the filesystem except through the effector. Resume = replay the
journal, reprocess dangling work, continue at the next model turn.
"""

from effector import Effector
from ledger import Ledger
from monitor import decide
from protocol import (
    EFFECT_EXECUTED, INTENT_ADMITTED, INTENT_DENIED, INTENT_PROPOSED,
    MODEL_TURN, RUN_FINISHED, RUN_RESUMED, RUN_STARTED,
)


class Agent:
    def __init__(self, journal_path, run_id, goal, capabilities, model,
                 workspace, clock=None):
        self.run_id = run_id
        self.goal = goal
        self.capabilities = capabilities
        self.model = model
        self.journal = Ledger(journal_path, clock=clock)
        self.effector = Effector(workspace)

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
            while True:
                response = self.model.turn(index, {"goal": self.goal})
                self.journal.append(MODEL_TURN, {
                    "run_id": self.run_id, "index": index, "response": response,
                })
                if response.get("kind") == "intent":
                    intent_id = f"intent-{index + 1}"
                    self.journal.append(INTENT_PROPOSED, {
                        "run_id": self.run_id, "intent_id": intent_id,
                        "intent": response["intent"],
                    })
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

    def _process_intent(self, intent: dict, intent_id: str) -> None:
        decision = decide(intent, self.capabilities)
        if decision["decision"] == "admit":
            self.journal.append(INTENT_ADMITTED, {
                "run_id": self.run_id, "intent_id": intent_id,
                "capability": decision["capability"],
                "reason": decision["reason"],
            })
            receipt = self.effector.execute(intent, intent_id)
            self.journal.append(EFFECT_EXECUTED, {
                "run_id": self.run_id, "intent_id": intent_id,
                "receipt": receipt,
            })
        else:
            self.journal.append(INTENT_DENIED, {
                "run_id": self.run_id, "intent_id": intent_id,
                "reason": decision["reason"],
            })

    def _replay(self) -> dict:
        started = finished = None
        model_turns = 0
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
            "pending_intent": last_proposed,
            "admitted_not_executed": admitted_not_executed,
        }
