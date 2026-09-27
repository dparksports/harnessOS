# M5-1 — The verifier framework

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m5/README.md`. Claims exist; nothing
verifies them. This prompt adds verifier **chains** — ordered, deterministic
checks whose verdicts are journaled.

## Scope
1. **`src/verifiers.py`** — a verifier is a pure function
   `(claim, context) -> {verdict, details}`; a **chain** runs verifiers in
   order until one returns `verified` or `rejected`; if all pass without
   certainty → `quarantined`. Built-ins:
   - `schema_check` — content parses and matches the declared shape for its
     `source_kind` (e.g. fetched HTML has a title; JSON payloads parse).
   - `size_sanity` — content within declared bounds (non-empty, ≤ cap).
   - `spot_reexec` — re-fetch/re-read the source and compare content hashes;
     mismatch → `rejected` (the source changed or is unfaithful).
   - `registered_source` — the source ref is in the run's
     `trusted_sources` capability list → `verified` (after schema_check).
2. **Policy wiring**: `trust.{kind}` values: `quarantine` (default; no
   verification attempted), `verify` (run the chain), `trusted` (short-circuit
   `registered_source` + schema only). Verdicts journaled as
   `claim.verdict {verdict, method: "chain-name.v1", details}`.
3. Chains are configured per `source_kind` in SPEC (v5): web =
   `[schema_check, size_sanity, spot_reexec]`; file-external =
   `[schema_check, size_sanity]`.

## Contract
Verifiers are pure — `spot_reexec` re-observes but decides nothing; the chain
combiner owns verdicts. Every verdict is journaled with its method.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: a well-formed fetch under `verify` policy → `verified` via the
chain; a body that changes between fetches (fixture serves different bytes)
→ `rejected`; oversized content → `rejected`; content under `quarantine`
policy → `quarantined` without any verifier running; verdict records carry
`method` and replay deterministically.

## Guardrails
No LLM-based verifiers in this milestone (deterministic only — cross-model
quorum is future work). Update `PROGRESS.md`.
