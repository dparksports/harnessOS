"""Day 13: the witness renderer — a metal run, narrated for spectators.

Reads a captured witness-console log and renders the run as it was seen:
every journal record with its place in the chain, every effect and
denial called out in plain language. Plain output when piped (ANSI-free
for streams and transcripts), color when on a terminal. The journal IS
the script; this is just the voice.
"""
import json
import os
import sys

USE_COLOR = sys.stdout.isatty()

C = {
    "genesis": "\033[97m",
    "admit": "\033[92m",
    "deny": "\033[91m",
    "effect": "\033[93m",
    "dim": "\033[90m",
    "reset": "\033[0m",
}


def c(kind, text):
    if not USE_COLOR:
        return text
    return C[kind] + text + C["reset"]


NARRATE = {
    "run.started": "the run begins — its goal and grants are now on the record",
    "intent.proposed": "an agent asks…",
    "intent.admitted": "admitted — a named capability covers it",
    "intent.denied": "DENIED — the refusal itself is journaled, forever",
    "effect.executed": "an effect happened in the world, receipt attached",
    "run.finished": "the run finishes; the chain holds every step of it",
}


def render(log_path):
    with open(log_path, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    out = []
    for line in lines:
        if line.startswith("harnessOS metal"):
            out.append(c("genesis", line))
        elif line.startswith(("sha256 self-test", "self-measurement")):
            out.append(c("dim", line))
        elif line.startswith("EFFECT"):
            out.append(c("effect", "  " + line))
        elif line.startswith("DENIED"):
            out.append(c("deny", "  " + line))
        elif line.startswith(("REFUSED", "REJECTED", "RECORD REFUSED")):
            out.append(c("deny", "  " + line))
        elif line.startswith(("run finished", "DAYS", "POWER-CUT")):
            out.append(c("admit", line))
        elif line.startswith("JOURNAL "):
            raw = line[len("JOURNAL "):].rstrip("\r")
            try:
                rec = json.loads(raw)
            except json.JSONDecodeError:
                # a line the cut tore ends anywhere; a line the kernel
                # finished ends as a record ends — and is then not torn
                # but malformed, which is the kernel's doing, not the
                # cut's (the first live session's final record: its
                # answer was cut off at a typographic dash)
                if raw.endswith(',"v":1}'):
                    out.append(c("deny", "  ⚡ MALFORMED record — the "
                                         "line is whole, so nothing tore "
                                         "it in transit: the kernel wrote "
                                         "a record that is not JSON"))
                else:
                    out.append(c("deny", "  ⚡ torn record — the power "
                                         "cut landed mid-print; this line "
                                         "is the moment of the cut, "
                                         "preserved"))
                continue
            rtype = rec["type"]
            head = rec["hash"][:12]
            kind = ("deny" if rtype == "intent.denied" else
                    "effect" if rtype == "effect.executed" else
                    "admit" if rtype == "intent.admitted" else "dim")
            out.append(c(kind, f"  seq {rec['seq']:>2} {rtype:<16} "
                               f"{head}… {NARRATE.get(rtype, '')}"))
    return "\n".join(out)


if __name__ == "__main__":
    print(render(sys.argv[1]))
