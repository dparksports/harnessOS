# M5-5 — Facts as artifacts: verified claims shared across runs

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m5/README.md`. Verification costs
compute; identical bodies re-fetched by other runs should not re-pay it. This
prompt makes **verified facts artifacts** — content-addressed, shared,
lineage-linked — and unifies M3's model gate as a verifier under the same
framework.

## Scope
1. **SPEC v5 addition**: verified claims are published to the registry as
   `fact` artifacts: content `{source_kind, source_ref, content_ref,
   verified_at, method}`; id is the claim's content address — so the same
   body from any source dedups to one fact.
2. **Fact reuse**: before running a verifier chain, the effector checks the
   registry for an existing `fact` with the same claim id → verdict
   `verified` via method `fact-cache` (journaled, zero re-verification).
   Rejected claim ids are remembered the same way (`rejected-claim` records
   in the registry) — a rejected source cannot be laundered by refetching
   under a different run.
3. **Unification**: `Registry.gate_status` for models is re-expressed as a
   fact lookup (an eval report is a verified claim about a model) — the M3
   semantics must be preserved exactly (same inputs → same statuses); the
   gate path just routes through the fact ledger internally.
4. `registry.all("fact")` enables an audit view: `cli.py facts` — every
   verified claim, its source, method, and the run that verified it.

## Contract
Facts are immutable artifacts. The claim id IS the dedup key — verification
is memoized by content, not by URL or path (same bytes from a different
source still re-verify: provenance matters).

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) run A verifies a fetched body; run B fetching the identical
body gets `fact-cache` verification with zero chain execution; (2) a rejected
claim id blocks re-verification even after refetch; (3) M3 gate tests still
pass unchanged (the unified path preserves semantics); (4) `facts` CLI lists
verified claims with provenance.

## Guardrails
The claim id includes provenance — same bytes, different source = different
claim. No new dependencies. Update `PROGRESS.md`.
