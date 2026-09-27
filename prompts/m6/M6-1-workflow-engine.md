# M6-1 — The workflow engine

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m6/README.md`. Manifests exist; this
prompt executes them as **governed multi-run plans** — every step is a run,
every intent still goes propose → decide → execute.

## Scope
1. **`RunManager.run_workflow(manifest_artifact_name, params, parent_run_id)`**:
   - Resolves the manifest from the registry, validates it, and checks
     `params` cover `inputs`.
   - Creates a **supervisor run** (journaled like any run) whose job is to
     execute the manifest's steps in order through the normal pipeline:
     `intents` steps expand to intents proposed by the supervisor (ids
     `wf-<step-name>.<n>`); `skill` steps propose `skill.run` with the
     step's params.
   - Step params are substituted from workflow `params` the same way skill
     templates are (`{{name}}` slots in intent literals).
2. **Capability narrowing at admission**: the supervisor's capabilities are
     exactly the manifest's `capabilities_required` merged with the caller's
     grants — a manifest can never run with more than it declared plus what
     the caller holds (the monitor enforces; escalation denied as everywhere).
3. Outputs: `outputs` paths are checked to exist after the run; missing →
     outcome `failed` with the missing output named.

## Contract
No new execution machinery — workflows compile down to the same intents,
capabilities, and journal records. A manifest step that would be denied by
the monitor is denied, full stop.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) a two-write manifest runs to `finished` with all outputs
present and `wf-`-prefixed intent ids in the journal; (2) a manifest whose
step uses an ungranted command → `intent.denied` at that step, outcome
`failed` (or `finished` with the denial recorded — assert the denial exists
and later steps still ran, per skill semantics); (3) missing declared output
→ outcome `failed` naming the output; (4) a manifest declaring more than its
steps use runs fine (over-declaration is allowed).

## Guardrails
The engine adds scheduling sugar, never authority. Update `PROGRESS.md`.
