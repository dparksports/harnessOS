"""Day 15a — a LIVE autonomous agent run on the Python kernel.

A real model (OpenAI-compatible endpoint, key from .env.local — never
committed, never journaled) drives a governed run end to end: it reads
two notes in its workspace and writes a real summary file. Every intent
is proposed to the monitor, decided, receipted, journaled; budgets and
narrowed capabilities wrap the whole session.

Prints the session beats; exits 0 only if the run finished, the artifact
exists, and the journal verifies.
"""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

env = dict(l.strip().split("=", 1) for l in open(os.path.join(REPO,
                                                            ".env.local"))
           if "=" in l)
os.environ.update(env)

from model import OpenAICompatModel  # noqa: E402
from scheduler import RunManager, RunSpec  # noqa: E402

NOTES = {
    "notes-a.txt": ("Observation log, node alpha.\n"
                    "The uplink failed twice this week (Tue, Fri), both "
                    "recovered by resume from the journal.\n"
                    "Power readings stable at 11.2 W idle.\n"),
    "notes-b.txt": ("Observation log, node beta.\n"
                    "Ulink healthy all week. One denied intent on the "
                    "record: an agent proposed fetching an ungranted "
                    "domain; the monitor refused.\n"
                    "Brownout drill scheduled; sensors read within "
                    "bounds.\n"),
}


def main():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="harnessos-live-")
    runs = os.path.join(tmp, "runs")
    model = OpenAICompatModel(env["HARNESSOS_MODEL_BASE_URL"],
                              env["HARNESSOS_MODEL_API_KEY"],
                              env["HARNESSOS_MODEL_NAME"])
    mgr = RunManager(runs)

    # seed the workspace the agent will work in
    ws = os.path.join(runs, "live-1", "workspace")
    os.makedirs(ws, exist_ok=True)
    for name, body in NOTES.items():
        with open(os.path.join(ws, name), "w") as f:
            f.write(body)

    spec = RunSpec(
        goal=("Protocol: (1) use a read_file intent on notes-a.txt; "
              "(2) use a read_file intent on notes-b.txt; (3) use a "
              "write_file intent to create summary.txt with exactly "
              "three lines comparing the two nodes' weeks; (4) only then "
              "respond final. Do not answer from imagination — the notes "
              "are in your workspace and must be read through intents."),
        capabilities={"allow_commands": []},   # no subprocess at all
        model=model,
        run_id="live-1",
        max_turns=12,
        max_total_tokens=6000,
    )
    print(f"LIVE SESSION — model {env['HARNESSOS_MODEL_NAME']}, "
          f"caps: workspace reads/writes only, budget 12 turns / 6k tokens")
    mgr.submit(spec)
    outcome = mgr.run_all().get("live-1")
    print(f"outcome: {outcome}")

    # evidence
    summary_path = os.path.join(ws, "summary.txt")
    artifact = None
    if os.path.exists(summary_path):
        artifact = open(summary_path).read().strip()
        print("--- summary.txt (the agent's deliverable) ---")
        for line in artifact.split("\n"):
            print("   ", line)
    journal = os.path.join(runs, "live-1", "journal.jsonl")
    records = [json.loads(l) for l in open(journal) if l.strip()]
    from ledger import verify_chain
    verify_chain(records)
    kinds = {}
    for r in records:
        kinds[r["type"]] = kinds.get(r["type"], 0) + 1
    print(f"journal: {len(records)} records, chain OK — {kinds}")
    denials = [r for r in records if r["type"] == "intent.denied"]
    if denials:
        print(f"denials on the record: {len(denials)} "
              f"({denials[0]['payload']['reason'][:60]})")
    usage = sum(int((r['payload'].get('usage') or {}).get('input_tokens') or 0)
                + int((r['payload'].get('usage') or {}).get('output_tokens')
                      or 0)
                for r in records if r["type"] == "model.turn")
    print(f"tokens metered: {usage}")
    ok = outcome == "finished" and artifact and len(records) > 4
    print("LIVE AGENT RUN (PYTHON KERNEL): " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
