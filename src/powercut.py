"""Power-cut trials (SPEC v3, M51): byte-granularity chaos, then RESUME.

chaos.py (M8) truncates at RECORD boundaries — tidy failures. Real flash
tears mid-write and loses unsynced tails wholesale; under a window ledger
that is the expected case, not the anomaly. Two trial families:

    powercut_trials(journal_bytes, verify_fn) -> report
        cut at EVERY byte offset, repair (torn-tail handling in
        Ledger.open), hand the surviving records to a verifier callback.
        Every trial must repair to a valid chain or fail closed with
        ChainError — never a silent divergence.

    powercut_resume_trials(cut) -> report
        the fencing claim itself, exercised. `cut_while_firing` runs a
        real fenced effect through the agent loop with an actuator that
        dies WITH the machine at the instant it fires: the journal bytes
        durable at that moment are the machine's whole surviving state.
        Then, for every byte offset of those bytes, the machine reboots,
        the kernel RESUMES, and the actuator's physical fires are counted
        ACROSS the cut (fencing_rule).

Why the second family exists: a prefix of a journal can never contain a
duplicate receipt, so inspecting prefixes says nothing about double
execution — the first "no double fire" check could not fail, because
nothing was ever resumed. What can fail is a resume that re-executes an
effect whose durable fence commit survived the cut.
"""

import contextlib
import io
import json
import os
import tempfile

from ledger import ChainError, Ledger, verify_chain
from protocol import (EFFECT_COMMIT, EFFECT_EXECUTED, EFFECT_SUPERSEDED,
                      INTENT_ADMITTED, INTENT_PROPOSED, MODEL_TURN)

BASE_MS = 1_760_000_000_000


def powercut_trials(journal_bytes: bytes, verify_fn, step: int = 1) -> dict:
    """Cut at every byte offset (or every `step`th for big journals).

    verify_fn(offset, records) -> list of violation strings; `records` is
    None when the kernel refused the prefix outright (ChainError)."""
    trials = 0
    violations = []
    outcomes = {"repaired": 0, "chain-error": 0}
    with tempfile.TemporaryDirectory() as tmp:
        for offset in range(0, len(journal_bytes) + 1, step):
            path = os.path.join(tmp, "cut.jsonl")
            with open(path, "wb") as f:
                f.write(journal_bytes[:offset])
            led = Ledger(path)
            try:
                # torn tails are the EXPECTED outcome of a cut — the
                # kernel's repair warning is noise here, keep it off stderr
                with contextlib.redirect_stderr(io.StringIO()):
                    led.open()
                outcomes["repaired"] += 1
                problems = verify_fn(offset, led.records)
            except ChainError:
                # a mid-envelope cut can leave a prefix that fails the
                # chain — acceptable ONLY as an explicit, raised failure
                outcomes["chain-error"] += 1
                problems = verify_fn(offset, None)
            finally:
                led.close()
            violations.extend(problems)
            trials += 1
    return {"trials": trials, "outcomes": outcomes,
            "violations": violations}


def chain_verifier(offset, records) -> list:
    """The repair claim as a verify_fn: whatever the kernel kept after a
    cut is a verifying chain, or the kernel said so (records is None)."""
    if records is None:
        return []
    try:
        verify_chain(records)
    except ChainError as e:
        return [f"cut at byte {offset}: repaired to a non-chain: {e}"]
    return []


# --- the fencing claim: cut while firing, resume at every byte -------------

class MachineLoss(BaseException):
    """The machine died here. Deliberately not an Exception: the kernel
    catches Exception around an effect, and after a power cut there is no
    kernel left to catch anything — nothing further is journaled."""


class _Actuator:
    """A simulated bus that counts physical fires — the actuator's own
    truth — and, when `die_at_fire`, keeps the journal bytes that were
    durable at the instant of the fire and takes the machine down."""

    def __init__(self, state_path, journal_path, die_at_fire):
        from devices import REFERENCE_CATALOG, SimBus
        self._bus = SimBus(state_path, REFERENCE_CATALOG)
        self.journal_path = journal_path
        self.die_at_fire = die_at_fire
        self.fires = []
        self.survivor = b""

    def __getattr__(self, name):
        return getattr(self._bus, name)

    def command(self, name, command, args):
        receipt = self._bus.command(name, command, args)
        if receipt.get("error"):
            raise RuntimeError(f"the actuator refused the command: "
                               f"{receipt['error']}")
        if self.die_at_fire:
            with open(self.journal_path, "rb") as f:
                self.survivor = f.read()
            self.fires.append((name, command))
            raise MachineLoss()
        self.fires.append((name, command))
        return receipt


def _records(raw: bytes) -> list:
    return [json.loads(line) for line in raw.split(b"\n") if line.strip()]


def _for(records, rtype, intent_id):
    return [r for r in records if r["type"] == rtype and
            r["payload"].get("intent_id") == intent_id]


def cut_while_firing(root, run_id="power-cut", intent=None) -> dict:
    """Run one fenced device.command through the real agent loop with an
    actuator that dies with the machine the instant it fires.

    Returns what the machine left behind — the input to
    powercut_resume_trials: {"run_id", "capabilities", "intent",
    "intent_id", "survivor", "after_fire"}. "survivor" is the journal
    durable AT the fire; "after_fire" extends it with the bytes the
    kernel would have written next (the receipt, possibly torn when the
    machine died a moment later), from an uncut twin of the same run.
    Raises AssertionError when the kernel's own order does not hold: the
    fence commit must be durable BEFORE the command is sent."""
    from agent import Agent
    from devices import REFERENCE_CATALOG
    from ledger import LogicalClock
    from model import CannedModel
    intent = dict(intent or {"kind": "device.command", "device": "valve-1",
                             "command": "set", "args": {"position": 7}})
    capabilities = {"allow_devices": [intent["device"]],
                    "_devices": REFERENCE_CATALOG}

    def run(name, die_at_fire):
        run_dir = os.path.join(root, name)
        os.makedirs(run_dir, exist_ok=True)
        journal = os.path.join(run_dir, "journal.jsonl")
        actuator = _Actuator(os.path.join(run_dir, "bus.json"), journal,
                             die_at_fire=die_at_fire)
        agent = Agent(journal, run_id, "move the actuator", capabilities,
                      CannedModel([{"kind": "intent", "intent": intent},
                                   {"kind": "final", "answer": "done"}]),
                      os.path.join(run_dir, "workspace"),
                      clock=LogicalClock(BASE_MS), device_bus=actuator)
        try:
            agent.run()
        except MachineLoss:
            pass
        finally:
            agent.journal.close()
        return journal, actuator

    journal, actuator = run(run_id, die_at_fire=True)
    if len(actuator.fires) != 1 or not actuator.survivor:
        raise AssertionError("the cut did not happen at the fire")
    survivor = actuator.survivor
    durable = _records(survivor)
    if not durable or durable[-1]["type"] != EFFECT_COMMIT or \
            durable[-1]["payload"].get("intent_id") != "intent-1":
        raise AssertionError("the command was sent before its fence "
                             "commit was durable")
    after_fire = survivor
    twin_journal, twin = run(run_id + "-uncut", die_at_fire=False)
    with open(twin_journal, "rb") as f:
        full = f.read()
    if len(twin.fires) == 1 and full.startswith(survivor):
        # the next record the kernel writes is the effect's receipt
        end = full.find(b"\n", len(survivor))
        if end != -1:
            after_fire = full[:end + 1]
    return {"journal": journal, "survivor": survivor,
            "after_fire": after_fire, "run_id": run_id,
            "capabilities": capabilities, "intent": intent,
            "intent_id": "intent-1"}


def regime_of(records, cut) -> str:
    """What the surviving prefix says about the interrupted effect."""
    intent_id = cut["intent_id"]
    committed = bool(_for(records, EFFECT_COMMIT, intent_id))
    executed = bool(_for(records, EFFECT_EXECUTED, intent_id))
    if committed and executed:
        return "receipt survived"
    if committed:
        return "commit survived, receipt lost"
    if _for(records, INTENT_ADMITTED, intent_id) or \
            _for(records, INTENT_PROPOSED, intent_id):
        return "admitted or proposed, no commit"
    for rec in records:
        if rec["type"] == MODEL_TURN:
            response = rec["payload"].get("response") or {}
            if response.get("kind") == "intent" and \
                    response.get("intent") == cut["intent"]:
                return "model turn survived, nothing proposed"
    return "run started, intent never durable"


def fencing_rule(regime, records_after, resume_fires, cut) -> list:
    """SPEC v3 across one cut, as violation strings (empty = holds).

    The kernel commits the fence BEFORE it executes (checked at the
    actuator by cut_while_firing), so the surviving prefix says what
    could already have happened, and what the resume may do:

      receipt survived                the effect is over: nothing again
      commit survived, receipt lost   it MIGHT have happened: supersede,
                                       never fire again
      proposed/admitted, no commit    nothing was sent: execute exactly
                                       once, under one fence
      model turn only                 same — the resume re-processes the
                                       turn, proposing the intent
      nothing durable                 nothing to fence
    """
    intent_id = cut["intent_id"]
    commits = _for(records_after, EFFECT_COMMIT, intent_id)
    executed = _for(records_after, EFFECT_EXECUTED, intent_id)
    superseded = _for(records_after, EFFECT_SUPERSEDED, intent_id)
    if regime in ("receipt survived",
                  "commit survived, receipt lost"):
        expected_fires, want_executed, want_superseded = \
            (0, int(regime == "receipt survived"),
             int(regime != "receipt survived"))
    elif regime == "run started, intent never durable":
        expected_fires, want_executed, want_superseded = 0, 0, 0
    else:
        expected_fires, want_executed, want_superseded = 1, 1, 0
    want_commits = int(regime != "run started, intent never durable")
    problems = []
    if resume_fires != expected_fires:
        problems.append(f"the actuator fired {resume_fires}x on resume "
                        f"(expected {expected_fires}x)")
    if len(commits) != want_commits:
        problems.append(f"{len(commits)} fence(s) exist for one intent "
                        f"(expected {want_commits})")
    if len(executed) != want_executed:
        problems.append(f"the effect was executed {len(executed)}x in all "
                        f"(expected {want_executed}x)")
    if len(superseded) != want_superseded:
        problems.append(f"the effect was superseded {len(superseded)}x "
                        f"(expected {want_superseded}x)")
    return problems


def powercut_resume_trials(cut, step: int = 1) -> dict:
    """For every byte offset of the cut's bytes: truncate, repair, RESUME
    the run with a fresh actuator, and check fencing_rule against the
    fires it counts. Returns {"trials", "regimes": {name: count},
    "violations": [str]}."""
    report = {"trials": 0, "regimes": {}, "violations": []}
    with tempfile.TemporaryDirectory() as tmp:
        journal = os.path.join(tmp, "resume.jsonl")
        for offset in range(0, len(cut["after_fire"]) + 1, step):
            with open(journal, "wb") as f:
                f.write(cut["after_fire"][:offset])
            led = Ledger(journal)
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    led.open()
                before = list(led.records)
            except ChainError as e:
                report["violations"].append(
                    f"byte {offset}: the surviving prefix does not repair "
                    f"({e})")
                continue
            finally:
                led.close()
            regime = regime_of(before, cut)
            workspace = os.path.join(tmp, f"resume-{offset}")
            report["regimes"][regime] = report["regimes"].get(regime, 0) + 1
            report["trials"] += 1
            try:
                fires, outcome = _resume(journal, cut, workspace)
                with open(journal, "rb") as f:
                    after = _records(f.read())
            except Exception as e:  # noqa: BLE001 — a kernel that cannot
                # resume IS the finding; record it and keep cutting
                report["violations"].append(
                    f"byte {offset} [{regime}]: the resume did not "
                    f"complete ({type(e).__name__}: {e})")
                continue
            problems = fencing_rule(regime, after, fires, cut)
            try:
                verify_chain(after)
            except ChainError as e:
                problems.append(f"the resumed journal is not a chain: {e}")
            if outcome.get("type") != "run.finished":
                problems.append("the resumed run did not finish")
            report["violations"].extend(f"byte {offset} [{regime}]: {p}"
                                        for p in problems)
    return report


def _resume(journal, cut, workspace):
    """Reboot: a fresh actuator; the kernel replays the repaired journal
    and continues the run. Returns (physical fires, the last record)."""
    from agent import Agent
    from ledger import LogicalClock
    from model import CannedModel
    os.makedirs(workspace, exist_ok=True)
    actuator = _Actuator(os.path.join(workspace, "bus.json"), journal,
                         die_at_fire=False)
    agent = Agent(journal, cut["run_id"], "move the actuator",
                  cut["capabilities"],
                  CannedModel([{"kind": "final", "answer": "resumed"}]),
                  workspace, clock=LogicalClock(BASE_MS),
                  device_bus=actuator)
    try:
        outcome = agent.run()
    finally:
        agent.journal.close()
    return len(actuator.fires), outcome


__all__ = ["powercut_trials", "powercut_resume_trials", "chain_verifier",
           "cut_while_firing", "fencing_rule", "regime_of", "MachineLoss",
           "verify_chain"]
