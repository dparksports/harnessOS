# M3-1 — ArchitectureSpec and the dry-run compiler

## Context
Read `PROGRESS.md`, `SPEC.md` (v3 so far), `prompts/m3/README.md`. Agents will
propose network designs; **compute must never be spent on a design that static
analysis can reject.** This prompt is the design stage: specs plus a checker.

## Scope
1. **SPEC v3 addition** — `arch_spec` artifact content schema:
   `{input_dim: int > 0, layers: [{kind: "linear", units: int > 0}...],
   seed: int}`. Dataset artifact content: `{"rows": [{"x": [float...],
   "y": float}...]}` (single-feature toy scale; `len(x) == input_dim`).
2. **`src/archspec.py`**:
   - `validate_spec(spec)` — raises `ValueError` on any schema violation
     (unknown layer kinds, non-positive dims, missing seed, empty layers).
   - `estimate(spec) -> {params, flops_per_sample, memory_bytes}` — pure
     arithmetic: params = Σ (in×out + out) over consecutive layers ending at
     the scalar output; flops = 2×params per sample; memory = 4 bytes/param.
   - `check_budget(spec, max_params)` — raises `SpecOverBudget` when
     `params > max_params`. The checker runs **before** any training is
     admitted (M3-2 wires it into the monitor path).
3. Dataset content validated too: `validate_dataset(content)` — rows present,
   `x` length matches the spec's `input_dim` (used at train admission).

## Contract
Pure functions only — no I/O, no registry access. The checker is a library;
admission wiring is M3-2's job.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: a two-layer spec's params match hand computation (e.g. input_dim=1,
[4, 1] → (1×4+4)+(4×1+1) = 13); flops/memory consistent; `check_budget`
rejects a [64, 1] spec under a 13-param budget; `validate_spec` rejects unknown
kinds, zero units, missing seed; `validate_dataset` rejects mismatched `x`
lengths.

## Guardrails
Stdlib only. Estimates are honest arithmetic, not guesses. Update `PROGRESS.md`.
