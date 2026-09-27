# V2 — Pass-by-reference and the context budget

## Context
Read `PROGRESS.md`, `SPEC.md` (v2), and `prompts/v0.2/README.md`. This prompt
implements the core efficiency rule: **big results live in the artifact store;
context receives a handle, not the bytes.**

## Scope
1. **SPEC.md v2 addition — artifact handles**: any tool result body larger than
   `INLINE_LIMIT` (2048 bytes) is stored whole under `artifacts/`; its receipt
   becomes `{kind, ref, bytes, preview, truncated: true}` where `preview` is
   the first 256 chars. Bodies at or under the limit stay inline as before.
   Applies to `run_command` stdout/stderr, `fetch_url` bodies, and `read_file`
   content. The **journal itself is never truncated** — the limit governs what
   enters the model context, not what is recorded.
2. **`src/context.py`** — context manager v0: `build_context(records, goal,
   capabilities, budget=8192)` returns the text block handed to the model:
   goal + capabilities pinned first; then journal-derived state, newest first;
   tool results replaced by `ref + preview` when handle-based; older turns
   compressed to one-line intent summaries. Must never exceed `budget` bytes.
3. **Agent loop**: `model.turn` payloads now carry the assembled context
   (replacing the bare `{goal}` of M0). Ranged `read_file` becomes the default:
   an unqualified read may return `truncated: true` with a `ref`.

## Contract
Determinism must survive: canned runs remain byte-identical (V1's fixture port
and V2's limits are fixed values, not environment-dependent). Envelope and M0
record types unchanged — receipts grow new *fields*, which is additive.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: a `run_command` producing ~8 KB of stdout yields a receipt with
`ref` + 256-char `preview`, and the full body exists at the artifact path;
`read_file` without `length` on a large file returns a handle; a property test
asserting `len(build_context(...)) <= budget` across randomized journal sizes;
the M0 byte-identical determinism test still passes.

## Guardrails
The ledger stays whole — receipts may reference artifacts, never replace them.
`INLINE_LIMIT` and `budget` are constants named in SPEC.md, not magic numbers.
Update `PROGRESS.md`.
