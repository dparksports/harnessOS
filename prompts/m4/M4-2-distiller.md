# M4-2 — The distiller: trace mining into skill artifacts

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m4/README.md`. Journals record what
agents *did*; the distiller compiles what they did *repeatedly and
successfully* into **skills** — procedural memory. This is the JIT: interpret
the first time, cache the compiled version.

## Scope
1. **SPEC v4 addition** — new artifact kind `skill`, content:
   `{"steps": [...], "required_capabilities": {...}, "params": [str...]}`.
   Steps are the canned-step shape (`{"kind": "intent", "intent": {...}}` /
   `{"kind": "final", ...}`) where a differing literal across source runs is
   replaced by a `{{param}}` slot; `params` lists the slot names.
2. **`src/distiller.py`** — `mine_skill(run_journals: [{run_id, records}])`:
   - Guard: every source run must be **successful** (`run.finished` present,
     zero `intent.denied`) — failures never distill.
   - Extract each run's effect/intent shape sequence; require ≥2 runs with
     **identical shape sequences** (same intent kinds in the same order);
     otherwise return `None` (nothing to distill).
   - Template: align the runs' intents position-wise; literals that are
     identical across runs stay constant; literals that differ become
     `{{param}}` slots named `p1, p2, …` in first-appearance order. `required
     _capabilities` = the intersection of the source runs' capabilities,
     filtered to the keys the steps actually exercise (commands/paths/domains
     appearing in the steps).
   - Deterministic: identical inputs → identical skill content → identical
     artifact id (M3 registry dedup applies).
3. Registration: `Registry.register(kind="skill", ...)` with lineage =
   source run ids. Nothing executes yet — that is M4-3.

## Contract
Mining reads journals and writes one artifact — it never mutates the sources,
and only success distills. Templating is positional and deterministic.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) two runs with the same shape but different `write_file` paths
distill into a skill with one `{{param}}` slot and constant kinds; (2) runs
with different shapes → `None`; (3) a source run containing a denial → `None`
(failures never distill); (4) mining the same journals twice yields the same
artifact id (registry dedup); (5) `required_capabilities` is the safe
intersection (a command appearing in steps but granted to only one source run
is **not** included — the subset check at invocation will surface it).

## Guardrails
No execution in this prompt. No new dependencies. Update `PROGRESS.md`.
