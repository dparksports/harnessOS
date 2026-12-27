"""The edge demo (M51): five beats, one PASS line — portability, fencing,
attenuation, degradation, egress, sensors, and the evaluation harness.

Windows-safe by construction: no signals, no POSIX-only syscalls; the
"crash" is a fresh process view over a durable journal, which is exactly
what a power cut leaves behind.
"""

import json
import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from agent import Agent                                   # noqa: E402
from devices import REFERENCE_CATALOG, SimBus             # noqa: E402
from egress import compile_acl                            # noqa: E402
from effector import Effector                             # noqa: E402
from fencing import mint_fence, modelcheck                # noqa: E402
from ledger import Ledger, LogicalClock, verify_chain     # noqa: E402
from modes import apply_mode, current_mode, narrow        # noqa: E402
from model import CannedModel                             # noqa: E402
from monitor import decide                                # noqa: E402
from os_tax import measure as tax_measure                 # noqa: E402
from powercut import (chain_verifier, cut_while_firing,  # noqa: E402
                      powercut_resume_trials, powercut_trials)
from protocol import (EFFECT_COMMIT, EFFECT_EXECUTED,     # noqa: E402
                      EFFECT_SUPERSEDED, INTENT_ADMITTED,
                      INTENT_PROPOSED, MODEL_TURN, RUN_STARTED)

BASE_MS = 1760000000000


class _StubManager:
    """Just enough RunManager for the approval queue and the turn loop."""

    def __init__(self, runs_dir):
        self.runs_dir = runs_dir

    def model_access_for(self, run_id):
        return {}

    def skill_requirements_for(self):
        return {}


def _records(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def beat1_fencing(tmp):
    runs = os.path.join(tmp, "runs")
    os.makedirs(runs, exist_ok=True)
    bus = SimBus(os.path.join(tmp, "bus.json"))
    caps = {"allow_devices": ["bolt-1", "valve-1"],
            "_devices": REFERENCE_CATALOG,
            "ask_on": {"intents": ["device.command"]}}
    steps = [{"kind": "intent", "intent": {
        "kind": "device.command", "device": "bolt-1",
        "command": "fire", "args": {}}},
        {"kind": "final", "answer": "done"}]
    journal = os.path.join(runs, "ignite", "journal.jsonl")

    # 1a: irreversible + no approval yet -> parked, nothing fired
    Agent(journal, "ignite", "fire the bolt", caps, CannedModel(steps),
          os.path.join(runs, "ignite", "workspace"),
          clock=LogicalClock(BASE_MS), run_manager=_StubManager(runs),
          device_bus=bus).run()
    asks = os.listdir(os.path.join(runs, "approvals"))
    assert asks
    assert bus._load()["bolt-1"].get("fired") is not True, \
        "irreversible command fired without a human"

    # 1b: the operator approves; the run resumes, fenced
    ask_path = os.path.join(runs, "approvals", asks[0])
    with open(ask_path) as f:
        ask = json.load(f)
    ask["decision"] = {"approved": True, "by": "operator"}
    with open(ask_path, "w") as f:
        json.dump(ask, f)
    Agent(journal, "ignite", "fire the bolt", caps, CannedModel(steps),
          os.path.join(runs, "ignite", "workspace"),
          clock=LogicalClock(BASE_MS), run_manager=_StubManager(runs),
          device_bus=bus).run()
    recs = _records(journal)
    fence = next(r["payload"]["fence"] for r in recs
                 if r["type"] == EFFECT_COMMIT)
    assert bus._load()["bolt-1"]["fired"] is True
    print(f"BEAT 1  fencing:           irreversible command approved by a "
          f"human, fence {fence[:14]}… committed (sync) before execution")

    # 1c: crash after commit, receipt lost — a second run commits, dies,
    # and the resume must SUPERSEDE, never re-fire
    j2 = os.path.join(runs, "valve", "journal.jsonl")
    intent = {"kind": "device.command", "device": "valve-1",
              "command": "set", "args": {"position": 25}}
    led = Ledger(j2, clock=LogicalClock(BASE_MS)).open()
    led.append(RUN_STARTED, {"run_id": "valve", "goal": "set",
                             "capabilities": {}})
    led.append(MODEL_TURN, {"run_id": "valve", "index": 0,
                            "response": {"kind": "intent",
                                         "intent": intent},
                            "usage": {"input_tokens": 1,
                                      "output_tokens": 1}})
    led.append(INTENT_PROPOSED, {"run_id": "valve", "intent_id": "intent-1",
                                 "intent": intent})
    led.append(INTENT_ADMITTED, {"run_id": "valve", "intent_id": "intent-1",
                                 "capability": "device:valve-1:set",
                                 "reason": "setup"})
    fence2 = mint_fence("valve", "intent-1")
    led.append(EFFECT_COMMIT, {"run_id": "valve", "intent_id": "intent-1",
                               "fence": fence2}, sync=True)
    led.close()  # <- the receipt never landed; the process died here
    valve_fires_before = bus._load()["valve-1"]["position"]
    Agent(j2, "valve", "set", caps,
          CannedModel([{"kind": "final", "answer": "resumed"}]),
          os.path.join(runs, "valve", "workspace"),
          clock=LogicalClock(BASE_MS), device_bus=bus).run()
    recs2 = _records(j2)
    assert any(r["type"] == EFFECT_SUPERSEDED for r in recs2)
    assert bus._load()["valve-1"]["position"] == valve_fires_before
    print(f"BEAT 1c crash resume:     commit-without-receipt SUPERSEDED — "
          f"the valve did not move twice (fencing held)")
    verify_chain(recs2)
    return j2


def beat2_attenuation():
    caps = {"allow_commands": ["echo"], "grant": {"max_effects": 2},
            "_usage": {"effects": 2, "tokens": 0}}
    decision = decide({"kind": "run_command", "argv": ["echo", "third"]},
                      caps)
    assert decision["decision"] == "deny"
    print(f"BEAT 2  attenuation:      grant exhausted (2/2 effects used) — "
          f"the third effect is denied ON THE RECORD, no wall clock involved")


def beat3_modes(tmp):
    path = os.path.join(tmp, "system.journal.jsonl")
    led = Ledger(path).open()
    apply_mode(led, "partitioned", "link-down")
    apply_mode(led, "brownout", "battery-low")
    apply_mode(led, "recovery", "brownout-critical")
    mode = current_mode(led.records)
    caps = narrow({"allow_domains": ["example.com"],
                   "allow_devices": ["therm-a"],
                   "_devices": REFERENCE_CATALOG}, mode)
    fetch = decide({"kind": "fetch_url", "url": "https://example.com/x"},
                   caps)
    read = decide({"kind": "device.read", "device": "therm-a",
                   "reading": "temperature"}, caps)
    assert fetch["decision"] == "deny" and read["decision"] == "admit"
    print(f"BEAT 3  degradation:      mode={mode} (journaled ladder) — "
          f"fetch suspended ({fetch['reason'].split(' (')[0]}), "
          f"sensors still readable")
    verify_chain(led.records)
    led.close()


def beat4_egress_and_sensors(tmp):
    ws = os.path.join(tmp, "ws")
    eff = Effector(ws, egress=compile_acl(["example.com"]))
    receipt = eff.execute({"kind": "fetch_url",
                           "url": "https://evil.example/exfil"}, "i-1")
    assert "egress:" in receipt["error"]
    # a spoofed sensor reading meets the believe pipe
    from verifiers import run_chain
    spoofed = json.dumps({"device": "therm-a", "reading": "temperature",
                          "value": 999.0, "unit": "C",
                          "bounds": [-40, 125], "tolerance": 2.0})
    verdict = run_chain("sensor", {"source_kind": "sensor",
                                   "source_ref": "therm-a.temperature"},
                        spoofed, reobserve=lambda ref: None)
    assert verdict["verdict"] == "rejected"
    print(f"BEAT 4  reachability:     fetch to an ungranted domain blocked "
          f"by the compiled ACL (no packet left); spoofed sensor reading "
          f"REJECTED by the believe pipe ({verdict['method']})")


def beat5_evidence(tmp, journal):
    report = modelcheck(max_crashes=3)
    assert not report["violations"]
    with open(journal, "rb") as f:
        journal_bytes = f.read()
    cuts = powercut_trials(journal_bytes, chain_verifier)
    assert not cuts["violations"]
    # the fencing claim itself: a real run cut WHILE the actuator fires,
    # resumed at every byte offset, fires counted across the cut
    resumed = powercut_resume_trials(cut_while_firing(
        os.path.join(tmp, "power-cut")))
    assert not resumed["violations"], resumed["violations"][:3]
    lost = resumed["regimes"]["commit survived, receipt lost"]
    tax = tax_measure(n=100)
    print(f"BEAT 5  evidence:         model check {report['paths']} "
          f"terminal worlds, 0 violations; power-cut {cuts['trials']} byte "
          f"offsets, all repaired")
    print(f"        resume:           cut while firing, resumed at "
          f"{resumed['trials']} byte offsets — {lost} with the fence "
          f"committed and the receipt lost were superseded; "
          f"0 second fires")
    print(f"        os tax:           append {tax['append_us_fsync']}µs "
          f"(fsync) / {tax['append_us_window']}µs (window, "
          f"W=50ms) · {tax['record_bytes_fsync']} B/record · "
          f"decide {tax['decision_us']}µs")


def main():
    tmp = tempfile.mkdtemp(prefix="harnessos-edge-")
    try:
        journal = beat1_fencing(tmp)
        beat2_attenuation()
        beat3_modes(tmp)
        beat4_egress_and_sensors(tmp)
        beat5_evidence(tmp, journal)
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("EDGE DEMO: PASS")


if __name__ == "__main__":
    main()
