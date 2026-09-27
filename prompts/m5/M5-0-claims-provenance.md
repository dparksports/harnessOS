# M5-0 — Claims and provenance

## Context
Read `PROGRESS.md`, `SPEC.md` (v4), `prompts/m5/README.md`. Tool results
currently flow into context as if trustworthy. This prompt makes every
observation an explicitly journaled **claim** with provenance.

## Scope
1. **SPEC v5 (additive)** — new record types:
   - `claim.observed {claim_id, source_kind, source_ref, content_ref}` —
     emitted for every `fetch_url` body and every `read_file` of content from
     outside the run workspace (`read-path` grants); workspace-local writes
     the run itself authored are *not* claims (the run is their provenance).
   - `claim.verdict {claim_id, verdict, method, details}` — verdicts:
     `verified | rejected | quarantined`; `method` names the verifier chain.
   - `claim_id` is content-addressed: `sha256:` of the canonical claim
     `{source_kind, source_ref, content_bytes}`.
   - Provenance: `source_kind ∈ {web, file-external}`, `source_ref` = URL or
     absolute path.
2. **Effector**: `fetch_url` and external `read_file` emit `claim.observed`
   (journaled by the agent after admission — the claim is recorded, then the
   receipt carries the `claim_id` alongside the existing handle/content).
3. **Trust policy** (capabilities, additive): `{"trust": {"web":
   "verify" | "quarantine", "file-external": ...}}` — default `quarantine`
   (fail closed). The policy decides *whether verification is attempted*;
   verdicts come from M5-1's verifiers.

## Contract
Claims are recorded observations, never executed. Journal envelope unchanged.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: a fetch from an explicitly allowed localhost fixture produces a
`claim.observed` with a stable content-addressed `claim_id`; the same body
twice → same claim_id; workspace-local reads produce no claims; default
policy (no `trust` key) → claim recorded with verdict `quarantined` (method
`policy-default`).

## Guardrails
No verdict logic yet (M5-1) — only recording + policy default. Update
`PROGRESS.md`.
