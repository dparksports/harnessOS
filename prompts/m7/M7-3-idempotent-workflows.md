# M7-3 — Idempotent read-only workflows

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m7/README.md`. Read-only workflows
(fetch + report, no side effects) are safe to memoize as a whole: same
manifest + same params + unchanged inputs → replay the recorded result.

## Scope
1. **SPEC v7 addition** — manifests gain `"readonly": true` and step-level
   purity: a readonly manifest's steps may only use intents that observe
   (`fetch_url`, `read_file`, `list_dir`, `model.infer`, `model.route`) —
   `validate_manifest` rejects mutating kinds in readonly manifests.
2. **Run cache**: `run_workflow` computes a key = `sha256:` of canonical
   `{manifest_id, params, fact_ids}` where `fact_ids` are the verified facts
   covering the run's fetches (inputs unchanged = same facts). A prior
   finished run with the same key and outcome `finished` → replay: skip
   execution, journal `run.replayed {of_run_id}` and return the recorded
   outputs. Cache miss → execute normally and publish the key.
3. Replay is honest: the replayed run's journal contains `run.replayed` plus
   a pointer to the source run — the audit trail shows the reuse.

## Contract
Only readonly manifests replay. Any mutating intent in the manifest's history
disqualifies it (enforced by validation, not by trust).

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a readonly fetch+report manifest run twice with the same
params → the second is `run.replayed` with identical outputs and zero new
effects; (2) changed facts (fixture body changes → new claim → new fact)
→ cache miss → real execution; (3) a mutating manifest cannot be marked
readonly (validation rejects).

## Guardrails
Replay is an optimization for observation, never for mutation. Update
`PROGRESS.md`.
