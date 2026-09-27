# V4 — Demo v2, audit close-out

## Context
Read `PROGRESS.md`, `SPEC.md` (v2), and `prompts/v0.2/README.md`. All v0.2
machinery exists. This prompt wires it into a second demo and closes out the
milestone. **M0's demo must still pass unchanged — that is the compatibility
gate.**

## Scope
1. **`demo/research_lite.py`** — the v0.2 demo:
   - Fixture: local `http.server` on fixed port 8901 serving one ~3 KB page
     (crosses the 2048-byte `INLINE_LIMIT` on purpose).
   - Scenario workspace pre-seeded with `notes.txt`; canned model steps:
     (1) `read_file notes.txt`, (2) `fetch_url http://127.0.0.1:8901/page`
     (allowed via `allow_domains: ["127.0.0.1:8901"]`), (3) `write_file
     summary.md` containing the fetched page title, (4) final answer.
   - Asserts in-process: the fetch receipt is a **handle** (`ref` + preview +
     `truncated: true`), the summary file exists, `run.finished` present, chain
     verifies. Exit 0 with a beat-by-beat printout in the three-beats style.
2. **Audit CLI** (`src/cli.py`): `summarize`/`audit_trail` learn the new
   intents and capability kinds (`domain:`, `read-path:`), and print
   handle-based receipts as `ref (N bytes, truncated)`.
3. **README.md**: v0.2 section — venv quickstart, real-model env configuration,
   the three new syscalls, pass-by-reference rule, research-lite demo.
4. **PROGRESS.md**: v0.2 close-out summary, mirroring the M0 format.

## Contract
M0 semantics untouched. `demo/three_beats.py` must pass with zero edits.

## Acceptance
```
bash scripts/test.sh                              # full suite green
python3 demo/three_beats.py                       # M0 demo: still PASS, unmodified
.venv/bin/python demo/research_lite.py            # v0.2 demo: exits 0
.venv/bin/python src/cli.py replay runs/research-lite/journal.jsonl
                                                  # fetch effect traced to the
                                                  # allow_domains grant
```

## Guardrails
No new dependencies. No changes to `scripts/test.sh`. Update `PROGRESS.md`
with the milestone close-out — this prompt ends the v0.2 chain.
