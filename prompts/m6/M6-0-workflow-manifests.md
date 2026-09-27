# M6-0 — Workflow manifests

## Context
Read `PROGRESS.md`, `SPEC.md` (v5), `prompts/m6/README.md`. Every milestone so
far drove runs from canned scripts or live models. This milestone makes plans
**declarative artifacts**. This prompt defines the manifest format and its
validator — the package spec of the platform.

## Scope
1. **SPEC v6 (additive)** — the workflow manifest, a JSON artifact:
   ```
   {"name": str, "version": "1.0",
    "inputs": [str...],                       // parameter names
    "steps": [{"name": str, "kind": "intents" | "skill",
               "intents": [intent...],        // kind=intents: literal intents
               "skill": str,                  // kind=skill: registry name
               "params": {...}}, ...],
    "capabilities_required": {...},           // same shape as capabilities
    "outputs": [str...]}                      // artifact paths produced
   ```
2. **`src/manifest.py`** (pure):
   - `validate_manifest(m)` — raises `ValueError` on: missing name/version,
     bad version shape, empty steps, duplicate step names, step kinds other
     than `intents|skill`, skill steps without a skill name, intents whose
     kinds are not in `INTENT_KINDS`, `capabilities_required` keys outside
     the known capability keys.
   - `required_capability_intersection(m)` — for docs/audit: the manifest's
     declared requirements must cover every literal in its steps; returns
     `{key: [values used by steps]}` and `check_coverage(m)` raises when a
     step uses something `capabilities_required` does not declare.
3. Manifests are registry artifacts: `registry.register("workflow", ...)`
   (add `"workflow"` to ARTIFACT_KINDS).

## Contract
Pure validation only — nothing runs yet (M6-1). The manifest cannot grant
capabilities; it can only *declare* what it needs.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: a valid two-step manifest validates; duplicate step names,
unknown kinds, undeclared capability usage, and bad versions all raise;
`check_coverage` catches a step using `curl` while `capabilities_required`
declares only `echo`; manifests round-trip through the registry.

## Guardrails
Stdlib only. Update `PROGRESS.md`.
