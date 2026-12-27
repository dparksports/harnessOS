"""Days 8-10: the power-cut drill on metal.

Beat 1 — a run in flight; QEMU is KILLED hard while the kernel is still
        handling a command (no clean shutdown, no drain). Whatever
        complete JOURNAL lines reached the host are the durable journal;
        a line the cut tore is not a record, and is not fed back.
Beat 2 — reboot. The host feeds every surviving record back as PREFIX
        lines; the guest re-verifies each with its own sha256 (envelope,
        seq, prev linkage) and continues the run to FINAL.
Beat 3 — the tamper: one flipped byte in a fed record must be REFUSED
        and the boot must halt (exit 5, not 3).

Acceptance: the resumed run's full journal (fed prefix + new records)
verifies as ONE chain under the frozen Python contract, and — unless the
cut left an intent half-done — carries exactly the decisions the real
agent loop makes (tools/oracle.py's anchor).

Known gap, reported rather than hidden: the metal resume does not
COMPLETE an intent the cut left dangling (a proposal with no decision,
an admission with no effect) — it continues with the next command.

    --sweep [STRIDE]   byte granularity on the metal itself: the cut
       boot's console text is truncated at every STRIDEth byte offset
       (default 97; 1 = every byte), each prefix's surviving records go
       to a FRESH boot, and the fed+new journal must chain under Python
       every time.

Needs the dev rig (QEMU on PATH or QEMU_PATH_OVERRIDE, the image built).
"""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "src"))

from metal_drive_lib import drive  # noqa: E402

SCENARIO_BEFORE_CUT = [
    "BEGIN",
    "INTENT run_command echo before the cut",
    "INTENT run_command curl evil.example/x",   # denied, on the record
]
CUT_AFTER = 3  # killed while handling this command

SCENARIO_RESUME = [
    "INTENT write_file after-the-cut.txt",
    "FINAL resumed after power cut",
]


def surviving_records(text):
    """The complete JOURNAL lines of a console log that parse as JSON,
    in order — the durable records. Returns (records, torn_lines): a
    line the cut tore (or a malformed one) is not a record."""
    records, torn = [], 0
    for line in text.split("\n"):
        if not line.startswith("JOURNAL "):
            continue
        raw = line[len("JOURNAL "):].rstrip("\r")
        try:
            json.loads(raw)
        except ValueError:
            torn += 1
            continue
        records.append(raw)
    return records, torn


def _dangling(prefix):
    """An intent the cut left half-done, if any (see the module note)."""
    decided, done = set(), set()
    for raw in prefix:
        payload = json.loads(raw)["payload"]
        kind = json.loads(raw)["type"]
        if kind == "intent.denied":
            decided.add(payload.get("intent_id"))
        elif kind == "effect.executed":
            done.add(payload.get("intent_id"))
    for raw in prefix:
        record = json.loads(raw)
        if record["type"] == "intent.proposed":
            intent_id = record["payload"].get("intent_id")
            if intent_id not in decided and intent_id not in done:
                return intent_id
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--sweep" in argv:
        stride = int(argv[argv.index("--sweep") + 1]) \
            if len(argv) > argv.index("--sweep") + 1 and \
            argv[argv.index("--sweep") + 1].isdigit() else 97
        return sweep(stride)
    from ledger import verify_chain
    from oracle import anchor_to_agent_loop
    tmp = os.environ.get("TEMP", "/tmp")
    log1 = os.path.join(tmp, "day810-cut.log")
    log2 = os.path.join(tmp, "day810-resume.log")
    log3 = os.path.join(tmp, "day810-tamper.log")

    # Beat 1: run until the cut
    code1, text1 = drive(SCENARIO_BEFORE_CUT, log1,
                         kill_after_command=CUT_AFTER,
                         cut_without_waiting=True)
    records, torn = surviving_records(text1)
    assert records and '"type":"run.started"' in records[0], \
        "the genesis record did not survive the cut"
    print(f"BEAT 1  power cut:          killed while handling a command; "
          f"{len(records)} records survived, {torn} torn line(s) dropped "
          f"(exit {code1})")
    dangling = _dangling(records)
    if dangling:
        print(f"        (known gap)        the cut left {dangling} "
              f"half-done; the metal resume continues past it")

    # Beat 2: resume with the fed prefix
    prefix_cmds = [f"PREFIX {r}" for r in records]
    code2, text2 = drive(prefix_cmds + SCENARIO_RESUME, log2)
    assert "REFUSED" not in text2, "fed prefix was refused"
    new_records, new_torn = surviving_records(text2)
    # the resumed journal contains the fed prefix (as JOURNAL echoes of
    # new appends only — the fed records are NOT re-printed; continuity
    # is proven by the chain: first NEW record's prev == last fed hash)
    print(f"BEAT 2  resume:             {len(records)} fed records "
          f"verified on metal; run continued, {len(new_records)} new "
          f"records, finished (exit {code2})")
    assert "run finished" in text2, "the resumed run did not finish"

    # chain continuity: rebuild full chain host-side = fed + new
    full = [json.loads(r) for r in records + new_records]
    verify_chain(full)
    print(f"BEAT 2b continuity:        fed+new = {len(full)} records — "
          f"ONE chain, verified under the Python contract")
    if dangling:
        print(f"BEAT 2c decisions:         not anchored — {dangling} was "
              f"left half-done by the cut (see the known gap above)")
    else:
        problems = anchor_to_agent_loop(records + new_records)
        assert not problems, problems[:3]
        print(f"BEAT 2c decisions:         every decision on the resumed "
              f"run is the real agent loop's")

    # Beat 3: tamper with one fed byte -> must refuse
    tampered = ("PREFIX " + records[1][:40] + "X" + records[1][41:])
    code3, text3 = drive(["BEGIN", tampered], log3)
    assert "REFUSED" in text3, "tampered prefix was accepted?!"
    print(f"BEAT 3  tamper:            one flipped byte in a fed record -> "
          f"REFUSED, boot halted (exit {code3})")
    print()
    print("POWER-CUT DRILL: PASS")
    return 0


def sweep(stride):
    """Every STRIDEth byte offset of the cut boot's console: a fresh
    boot resumes from the records that survived that much of the log."""
    from ledger import verify_chain
    tmp = os.environ.get("TEMP", "/tmp")
    log1 = os.path.join(tmp, "day810-sweep-cut.log")
    log = os.path.join(tmp, "day810-sweep-resume.log")
    code, cut_text = drive(SCENARIO_BEFORE_CUT, log1,
                           kill_after_command=CUT_AFTER,
                           cut_without_waiting=True)
    everything, torn = surviving_records(cut_text)
    print(f"SWEEP   the cut boot:       {len(everything)} records, "
          f"{torn} torn line(s); console {len(cut_text)} bytes")
    booted = chained = refused = 0
    for offset in range(0, len(cut_text) + 1, stride):
        prefix, _ = surviving_records(cut_text[:offset])
        if not prefix:  # nothing durable yet: there is no run to resume
            continue
        _, text = drive([f"PREFIX {r}" for r in prefix] + SCENARIO_RESUME,
                        log)
        booted += 1
        new_records, _ = surviving_records(text)
        try:
            verify_chain([json.loads(r) for r in prefix + new_records])
            if "REFUSED" in text or not new_records:
                raise ValueError("the boot did not resume cleanly")
        except Exception as e:  # noqa: BLE001 — the sweep reports it
            refused += 1
            print(f"  byte {offset}: {len(prefix)} fed -> FAILED: {e}")
            continue
        chained += 1
    print(f"SWEEP   resumed on metal:   {chained}/{booted} boots chained "
          f"under Python (stride {stride})")
    if refused or not booted:
        print("POWER-CUT SWEEP: FAIL")
        return 1
    print("POWER-CUT SWEEP: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
